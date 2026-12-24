"""``GitCli``: the git ports on the system ``git``, with the remote's refs and the renames."""

import asyncio
import shutil
from asyncio.subprocess import DEVNULL, PIPE
from collections.abc import Sequence
from contextlib import suppress
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Self
from urllib.parse import urlsplit

from exactdocs.ingestion.adapters.driven.git_cli._answers import (
    failure,
    parse,
    parse_renames,
    pick_fingerprint,
)
from exactdocs.ingestion.adapters.driven.git_cli._disk import make_folder
from exactdocs.ingestion.adapters.driven.git_cli._folder._commits import (
    fetch_commit,
    prepare,
    repository_url_is_ssh,
    valid_ref,
)
from exactdocs.ingestion.adapters.driven.git_cli._folder._trees import GitTrees
from exactdocs.ingestion.adapters.driven.git_cli._process._auth import Auth
from exactdocs.ingestion.adapters.driven.git_cli._process._pipes import settle
from exactdocs.ingestion.constants._git import (
    _ARTICLE_PATHSPEC,
    _COMMIT,
    _KEYGEN_SECONDS,
    MAX_FETCH_BYTES,
    MAX_FETCH_FILES,
    MAX_STDOUT,
    MAX_TREE_LISTING_BYTES,
    RENAME_LIMIT,
    RENAME_TIMEOUT_SECONDS,
    TIMEOUT_SECONDS,
)
from exactdocs.ingestion.errors import GitNotInstalledError, InvalidRepositoryUrlError, UrlProblem
from exactdocs.ingestion.models import Credential, GitRename, RemoteRefs, RepositoryUrl
from exactdocs_kernel import OutboundNetwork


@dataclass(frozen=True, slots=True, kw_only=True)
class GitCli(GitTrees):
    """Implements ``ports.driven.GitRemote`` with ``git ls-remote``."""

    max_output: int = MAX_STDOUT
    """The most bytes ``ls-remote`` or a rename listing may print."""
    rename_timeout: float = RENAME_TIMEOUT_SECONDS
    """For a whole rename detection."""
    rename_limit: int = RENAME_LIMIT
    """Git's `-l`: no similarity search above limit x limit pairs."""

    @classmethod
    def locate(
        cls,
        *,
        timeout: float = TIMEOUT_SECONDS,
        work_root: Path | None = None,
        known_hosts: Path | None = None,
        network: OutboundNetwork | None = None,
        max_tree_listing_bytes: int = MAX_TREE_LISTING_BYTES,
        max_fetch_files: int = MAX_FETCH_FILES,
        max_fetch_bytes: int = MAX_FETCH_BYTES,
    ) -> Self:
        """Find ``git`` on ``PATH``; raises ``GitNotInstalledError`` when it is missing.

        Args:
            timeout: Seconds one call that is not a fetch may take.
            work_root: Where fetches get their folders; the temp dir when None.
            known_hosts: Remembered SSH host keys; none are kept when None.
            network: The outbound proxy, NO_PROXY and CA bundle; this process's standard
                variables when None.
            max_tree_listing_bytes: The most bytes a preview's tree listing may print.
            max_fetch_files: The most files a fetch folder may hold.
            max_fetch_bytes: The most bytes a fetch folder may hold.

        Returns:
            The adapter, with the other settings at their defaults.

        Raises:
            GitNotInstalledError: There is no ``git`` on ``PATH``.
        """
        git = shutil.which("git")
        if git is None:
            raise GitNotInstalledError
        found = cls(
            git=git,
            timeout=timeout,
            work_root=work_root,
            known_hosts=known_hosts,
            max_tree_listing_bytes=max_tree_listing_bytes,
            max_fetch_files=max_fetch_files,
            max_fetch_bytes=max_fetch_bytes,
        )
        return found if network is None else replace(found, network=network)

    async def list_refs(
        self,
        repository: RepositoryUrl,
        *patterns: str,
        credential: Credential | None = None,
    ) -> RemoteRefs:
        """Run ``git ls-remote --symref`` and parse it.

        Args:
            repository: The repository.
            *patterns: Ref patterns to list; every ref when empty.
            credential: The library's credential, if any.

        Returns:
            The refs, with the default branch when ``HEAD`` was listed.

        Raises:
            InvalidRepositoryUrlError: The URL or a pattern would be read as a git option.
            failure: git failed: ``RepositoryUnreachableError``, ``NotAGitRepositoryError``,
                ``RepositoryAuthRequiredError`` or (over ssh) ``HostKeyChangedError``, as its output
                says.
        """
        if repository.url.startswith("-") or any(p.startswith("-") for p in patterns):
            raise InvalidRepositoryUrlError(UrlProblem.GIT_OPTION)
        # A local repository owned by someone else (a read-only mount) is refused by git unless
        # `safe.directory` allows it. `-c` is not passed to the upload-pack git starts for a local
        # path, so a global config file of ours says it, for `file:` URLs only.
        local = repository.url.lower().startswith("file:")
        output = await self._run(
            ["ls-remote", "--symref", "--", repository.url, *patterns],
            cap=self.max_output,
            trust_local=local,
            auth=Auth.of(repository, credential),
        )
        if output.code:
            raise failure(output.stderr, ssh=repository.transport == "ssh")
        return parse(output.stdout.decode(errors="replace"))

    async def host_key_fingerprint(self, repository: RepositoryUrl) -> str | None:
        """Return the ``SHA256:`` fingerprint ssh remembered for the host (ed25519 first).

        Args:
            repository: The repository.

        Returns:
            The fingerprint; None when the URL is not SSH, no key is known, or ``ssh-keygen``
            is missing, fails or takes too long.
        """
        keygen = shutil.which("ssh-keygen")
        if repository.transport != "ssh" or self.known_hosts is None or keygen is None:
            return None
        port = urlsplit(repository.url).port if "://" in repository.url else None
        name = f"[{repository.hostname}]:{port}" if port else repository.hostname
        try:
            process = await asyncio.create_subprocess_exec(
                keygen, "-l", "-F", name, "-f", str(self.known_hosts),
                stdin=DEVNULL, stdout=PIPE, stderr=DEVNULL,
            )  # fmt: skip
        except OSError:
            return None
        try:
            async with asyncio.timeout(_KEYGEN_SECONDS):
                out, _ = await process.communicate()
        except TimeoutError:
            return None
        finally:
            # Also on cancellation: ssh-keygen must not outlive the call, nor its pipe.
            if process.returncode is None:
                with suppress(ProcessLookupError):
                    process.kill()
            await settle(process)
        return pick_fingerprint(out.decode(errors="replace"))

    async def renames(
        self,
        repository: RepositoryUrl,
        old_sha: str,
        new_sha: str,
        *,
        refs: Sequence[str] = (),
        credential: Credential | None = None,
    ) -> Sequence[GitRename]:
        """Implement ``RenameSource.renames``.

        Cost, measured on ``fastapi/fastapi`` 0.100.0 to 0.115.0 (about 1,400 Markdown files):
        fetching both commits as ``--depth=1 --filter=blob:none`` takes about 1 s and 250 KB (trees
        only), and ``diff-tree -M`` then fetches about 1 MB of blobs in one more second: only the
        files that were added or deleted (Markdown ones, by pathspec) are read to score renames
        with edits. Exact renames (same blob) need no blobs at all. Bounds: a fetch slot (shared
        with imports), ``rename_timeout`` for everything, the folder size watchdog, and
        ``rename_limit`` (git skips the similarity search when added x deleted files exceed
        limit squared; exact renames are still found). The rename limit bounds CPU, not
        downloads: a hostile repository with huge added and deleted Markdown files is stopped by
        the size watchdog and the deadline.

        Args:
            repository: The repository.
            old_sha: The commit the version served before.
            new_sha: The commit it serves now.
            refs: Full ref names to try when a bare SHA is refused.
            credential: The library's credential, if any.

        Returns:
            The Markdown renames, at most ``MAX_RENAMES``.

        Raises:
            InvalidRepositoryUrlError: The URL, a SHA or a ref could be read as a git option.
            failure: ``diff-tree`` failed: ``RepositoryUnreachableError``,
                ``NotAGitRepositoryError``, ``RepositoryAuthRequiredError`` or (over ssh)
                ``HostKeyChangedError``, as its output says.
        """
        if (
            repository.url.startswith("-")
            or not repository.url.isprintable()
            or not (_COMMIT.fullmatch(old_sha) and _COMMIT.fullmatch(new_sha))
            or not all(valid_ref(ref) for ref in refs)
        ):
            raise InvalidRepositoryUrlError(UrlProblem.GIT_OPTION)
        async with self.fetch_slots:
            if self.work_root is not None:
                await asyncio.to_thread(self.work_root.mkdir, parents=True, exist_ok=True)
            folder = Path(await asyncio.to_thread(make_folder, self.work_root))
            try:
                url = repository.url
                deadline = asyncio.get_running_loop().time() + self.rename_timeout
                git = self._stepper(folder, url, deadline, Auth.of(repository, credential))
                ssh = repository_url_is_ssh(url)
                await prepare(git, folder, url, "", ssh=ssh)
                for sha in (new_sha, old_sha):
                    await fetch_commit(git, sha, refs, ssh=ssh)
                out = await git(
                    "diff-tree", "-r", "-z", "--name-status", "--diff-filter=R", "-M",
                    f"-l{self.rename_limit}", "--no-ext-diff", old_sha, new_sha,
                    "--", *_ARTICLE_PATHSPEC,
                    cap=self.max_output,  # MAX_RENAMES long paths; `parse_renames` truncates
                )  # fmt: skip
                if out.code:
                    raise failure(out.stderr, ssh=ssh)
                return parse_renames(out.stdout)
            finally:
                shutil.rmtree(folder, ignore_errors=True)
