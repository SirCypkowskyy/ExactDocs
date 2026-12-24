"""Make a fetch folder a repository and fetch one commit into it, without blobs."""

import asyncio
import json
import os
from collections.abc import Awaitable, Callable, Sequence
from pathlib import Path

from exactdocs.ingestion.adapters.driven.git_cli._answers import failure
from exactdocs.ingestion.adapters.driven.git_cli._process._output import Output
from exactdocs.ingestion.constants._git import _ATTRIBUTES, _CONFIG, _GONE, _REF
from exactdocs.ingestion.errors import CommitUnavailableError


async def prepare(
    git: Callable[..., Awaitable[Output]], folder: Path, url: str, sparse: str, *, ssh: bool
) -> None:
    """Make ``folder`` an empty repository that fetches commits without blobs from ``url``.

    Args:
        git: Runs one git step in ``folder``.
        folder: The empty folder.
        url: The repository URL, written into the config as ``origin``.
        sparse: The sparse-checkout file's text.
        ssh: Whether the repository is reached over ssh.

    Raises:
        failure: ``git init`` failed: ``RepositoryUnreachableError``, ``NotAGitRepositoryError``,
            ``RepositoryAuthRequiredError`` or (over ssh) ``HostKeyChangedError``, as its output
            says.
    """
    init = await git("init", "-q", "--template=")
    if init.code:
        raise failure(init.stderr, ssh=ssh)
    await asyncio.to_thread(_write_config, folder, url, sparse)


async def fetch_commit(
    git: Callable[..., Awaitable[Output]], sha: str, refs: Sequence[str], *, ssh: bool
) -> None:
    """Fetch ``sha`` alone (depth 1, no blobs); ``refs`` are tried if the server refuses a SHA.

    Args:
        git: Runs one git step in the repository folder.
        sha: The full SHA of the commit.
        refs: Full ref names to try when a bare SHA is refused.
        ssh: Whether the repository is reached over ssh.

    Raises:
        failure: A fetch failed for another reason than an unknown object:
            ``RepositoryUnreachableError``, ``NotAGitRepositoryError``,
            ``RepositoryAuthRequiredError`` or (over ssh) ``HostKeyChangedError``, as its output
            says.
        CommitUnavailableError: Neither the SHA nor any ref brought that commit.
    """
    for target in (sha, *refs):
        out = await git(
            "fetch", "-q", "--depth=1", "--filter=blob:none", "--no-tags",
            "--no-recurse-submodules", "origin", target,
        )  # fmt: skip
        if out.code and not _GONE.search(out.stderr):
            raise failure(out.stderr, ssh=ssh)
        if not out.code:
            head = await git("rev-parse", "--verify", "-q", "FETCH_HEAD^{commit}")
            if head.stdout.decode().strip() == sha:
                return
    raise CommitUnavailableError


def _write_config(folder: Path, url: str, sparse: str) -> None:
    """Write the repository's config, sparse-checkout file and attributes.

    Args:
        folder: The repository folder.
        url: The repository URL.
        sparse: The sparse-checkout file's text.
    """
    git_dir = folder / ".git"
    quoted = json.dumps(url, ensure_ascii=False)  # git unescapes \\ and \" in quoted values
    config = _CONFIG.format(null=os.devnull, url=quoted)
    (git_dir / "config").write_text(config, "utf-8")
    (git_dir / "info").mkdir(exist_ok=True)
    (git_dir / "info" / "sparse-checkout").write_text(sparse, "utf-8")
    (git_dir / "info" / "attributes").write_text(_ATTRIBUTES, "utf-8")


def valid_ref(ref: str) -> bool:
    """Tell whether this is a full ref name that cannot be read as a refspec.

    Args:
        ref: A ref name such as ``refs/tags/v1``.

    Returns:
        True when git can take it as a fetch target safely.
    """
    return bool(
        _REF.fullmatch(ref)
        and ".." not in ref
        and "//" not in ref
        and not ref.endswith(("/", ".", ".lock"))
        and not any(part.startswith(".") or part.endswith(".lock") for part in ref.split("/"))
    )


def repository_url_is_ssh(url: str) -> bool:
    """Tell whether git reaches this URL over ssh (``ssh://`` or scp-like ``user@host:path``).

    Args:
        url: A repository URL.

    Returns:
        True for ``ssh://`` and for anything without ``://``.
    """
    return "://" not in url or url.lower().startswith("ssh://")
