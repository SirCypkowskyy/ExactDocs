"""Single files of a fetched commit: tree entries, links followed one hop, capped blobs."""

import asyncio
import posixpath
from collections.abc import Sequence

from exactdocs.ingestion.adapters.driven.git_cli._answers import failure
from exactdocs.ingestion.adapters.driven.git_cli._disk import measure
from exactdocs.ingestion.adapters.driven.git_cli._folder._fetched import Trees
from exactdocs.ingestion.adapters.driven.git_cli._too_big import OutputTooBigError
from exactdocs.ingestion.constants._git import (
    _ENTRY_FIELDS,
    _FILE_MODES,
    _GIT_OVERHEAD,
    _MAX_LINK_BYTES,
)
from exactdocs.ingestion.errors import RepositoryTooLargeError
from exactdocs.ingestion.models import FetchedFile, ProblemCode


async def tree_entries(
    trees: Trees, commit_sha: str, literal: Sequence[str]
) -> dict[str, tuple[str, str]]:
    """List the tree entries of literal paths: ``(mode, blob SHA)`` by path, blobs only.

    Args:
        trees: The blob-less fetch.
        commit_sha: The commit.
        literal: ``:(literal)`` pathspecs.

    Returns:
        The entries found.

    Raises:
        failure: ``ls-tree`` failed: ``RepositoryUnreachableError``, ``NotAGitRepositoryError``,
            ``RepositoryAuthRequiredError`` or (over ssh) ``HostKeyChangedError``, as its output
            says.
    """
    out = await trees.git("ls-tree", "-z", "--full-tree", commit_sha, "--", *literal)
    if out.code:
        raise failure(out.stderr, ssh=trees.ssh)
    found: dict[str, tuple[str, str]] = {}
    for entry in out.stdout.split(b"\0"):
        head, _, path = entry.partition(b"\t")
        parts = head.decode(errors="replace").split()
        if path and len(parts) == _ENTRY_FIELDS and parts[1] == "blob":
            found[path.decode(errors="replace")] = (parts[0], parts[2])
    return found


async def link_target(
    trees: Trees, commit_sha: str, path: str, blob: str
) -> tuple[str, str] | FetchedFile:
    """Follow a symlink one hop, inside the repository only.

    Args:
        trees: The blob-less fetch.
        commit_sha: The commit.
        path: The link's path.
        blob: The link's blob (its target, as text).

    Returns:
        The target's ``(mode, blob SHA)``, or why the link is not followed.
    """
    text = await read_blob(trees, blob, _MAX_LINK_BYTES)
    refused = FetchedFile(problem="a link that leads nowhere usable", code=ProblemCode.NOT_A_FILE)
    if text.data is None:
        return refused
    target_text = text.data.decode(errors="replace")
    target = posixpath.normpath(posixpath.join(posixpath.dirname(path), target_text))
    parts = target.split("/")
    if (
        target_text.startswith("/")
        or not target_text.isprintable()
        or parts[0] in {"..", "."}
        or any(p.lower() == ".git" for p in parts)
    ):
        return refused
    found = (await tree_entries(trees, commit_sha, [f":(literal){target}"])).get(target)
    if found is None or found[0] not in _FILE_MODES:
        return refused
    return found


async def read_blob(trees: Trees, blob: str, max_bytes: int) -> FetchedFile:
    """Read one blob, capped at ``max_bytes`` (download included).

    Args:
        trees: The blob-less fetch.
        blob: The blob's SHA.
        max_bytes: The most it may be.

    Returns:
        Its bytes, or why not.

    Raises:
        failure: ``cat-file`` failed: ``RepositoryUnreachableError``, ``NotAGitRepositoryError``,
            ``RepositoryAuthRequiredError`` or (over ssh) ``HostKeyChangedError``, as its output
            says.
    """
    used, _ = await asyncio.to_thread(measure, trees.folder)
    try:
        data = await trees.git(
            "cat-file", "blob", blob, cap=max_bytes, watch_bytes=used + max_bytes + _GIT_OVERHEAD
        )
    except OutputTooBigError, RepositoryTooLargeError:
        return FetchedFile(problem=f"larger than {max_bytes} bytes", code=ProblemCode.TOO_LARGE)
    if data.code:
        raise failure(data.stderr, ssh=trees.ssh)
    return FetchedFile(data=bytes(data.stdout))
