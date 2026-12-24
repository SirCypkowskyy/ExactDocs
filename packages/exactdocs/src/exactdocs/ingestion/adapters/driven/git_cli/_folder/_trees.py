"""``GitTrees``: list and read a commit's files without a checkout."""

import asyncio
import math
import shutil
from collections.abc import AsyncGenerator, Sequence
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from pathlib import Path

from exactdocs.ingestion.adapters.driven.git_cli._answers import failure, tree_files
from exactdocs.ingestion.adapters.driven.git_cli._disk import make_folder, measure
from exactdocs.ingestion.adapters.driven.git_cli._folder._blobs import (
    link_target,
    read_blob,
    tree_entries,
)
from exactdocs.ingestion.adapters.driven.git_cli._folder._checkouts import GitCheckouts
from exactdocs.ingestion.adapters.driven.git_cli._folder._commits import (
    fetch_commit,
    prepare,
    repository_url_is_ssh,
    valid_ref,
)
from exactdocs.ingestion.adapters.driven.git_cli._folder._fetched import Trees
from exactdocs.ingestion.adapters.driven.git_cli._process._auth import Auth
from exactdocs.ingestion.adapters.driven.git_cli._too_big import OutputTooBigError
from exactdocs.ingestion.constants._git import (
    _COMMIT,
    _FILE_MODES,
    _GIT_OVERHEAD,
    _LINK_MODE,
    _ROOT_NAME,
    MAX_PREVIEWS,
    PREVIEW_WAIT_SECONDS,
)
from exactdocs.ingestion.errors import (
    InvalidRepositoryUrlError,
    PreviewBusyError,
    RepositoryTooLargeError,
    TreeTooLargeError,
    UrlProblem,
)
from exactdocs.ingestion.models import Credential, FetchedFile, ProblemCode, RepositoryUrl


@dataclass(frozen=True, slots=True, kw_only=True)
class GitTrees(GitCheckouts):
    """Implements ``ports.driven.RepositoryTree`` and ``RepositoryFiles``, without a checkout."""

    preview_wait: float = PREVIEW_WAIT_SECONDS
    """How long a preview waits for a slot."""
    preview_slots: asyncio.Semaphore = field(
        default_factory=lambda: asyncio.Semaphore(MAX_PREVIEWS), compare=False, repr=False
    )
    """Previews wait here, apart from imports: a flood of dry runs must not starve the importer."""

    async def list_files(
        self,
        repository: RepositoryUrl,
        commit_sha: str,
        *,
        refs: Sequence[str] = (),
        credential: Credential | None = None,
    ) -> list[str]:
        """Implement ``RepositoryTree.list_files``: fetch the trees only, run ``git ls-tree``.

        The same hardening, deadline (``fetch_timeout``), size watchdog and process ``slots`` as
        ``fetch``, with ``preview_slots`` of its own. No blob is downloaded and nothing is checked
        out. More than ``max_tree_listing_bytes`` of listing is an error (``TreeTooLargeError``):
        git is stopped as soon as it prints more, so no more than that is ever held.

        Args:
            repository: The repository.
            commit_sha: The full SHA of the commit.
            refs: Full ref names to try when a bare SHA is refused.
            credential: The library's credential, if any.

        Returns:
            The path of every file, links left out, lossy-decoded.

        Raises:
            TreeTooLargeError: The listing is longer than ``max_tree_listing_bytes``.
            failure: ``ls-tree`` failed: ``RepositoryUnreachableError``,
                ``NotAGitRepositoryError``, ``RepositoryAuthRequiredError`` or (over ssh)
                ``HostKeyChangedError``, as its output says.
        """
        async with self._trees(repository, commit_sha, refs, credential) as trees:
            try:
                out = await trees.git(
                    "ls-tree",
                    "-r",
                    "-z",
                    "--full-tree",
                    commit_sha,
                    cap=self.max_tree_listing_bytes,
                )
            except OutputTooBigError:
                raise TreeTooLargeError(self.max_tree_listing_bytes) from None
            if out.code:
                raise failure(out.stderr, ssh=trees.ssh)
            return tree_files(out.stdout)

    async def read_file(
        self,
        repository: RepositoryUrl,
        commit_sha: str,
        path: str,
        *,
        max_bytes: int,
        refs: Sequence[str] = (),
        credential: Credential | None = None,
    ) -> FetchedFile:
        """Implement ``RepositoryTree.read_file``: the trees, then that one blob, lazily.

        Runs under a preview slot like ``list_files``, never an import's ``fetch_slots``. The
        tree entry must be a regular file (not a link, a folder or a submodule). The blob is
        then read with ``cat-file`` (the partial clone fetches only it); its output is capped at
        ``max_bytes`` and the download by a watchdog limit of what is already there plus
        ``max_bytes`` and git's overhead, so a huge file costs at most that much.

        Args:
            repository: The repository.
            commit_sha: The full SHA of the commit.
            path: A file name at the repository's root.
            max_bytes: The most the file may be.
            refs: Full ref names to try when a bare SHA is refused.
            credential: The library's credential, if any.

        Returns:
            The file's bytes; empty when the commit has no such file; a ``problem`` when it is
            not a regular file or is larger than ``max_bytes``.

        Raises:
            ValueError: ``path`` is not a plain file name at the root.
            failure: git failed: ``RepositoryUnreachableError``, ``NotAGitRepositoryError``,
                ``RepositoryAuthRequiredError`` or (over ssh) ``HostKeyChangedError``, as its output
                says.
        """
        if not _ROOT_NAME.fullmatch(path):
            message = f"not a plain root file name: {path!r}"
            raise ValueError(message)
        async with self._trees(repository, commit_sha, refs, credential) as trees:
            out = await trees.git(
                "ls-tree", "-z", "--full-tree", commit_sha, "--", f":(literal){path}"
            )
            if out.code:
                raise failure(out.stderr, ssh=trees.ssh)
            entry = out.stdout.split(b"\0")[0]
            if not entry:
                return FetchedFile()
            mode, kind, blob = entry.partition(b"\t")[0].decode().split()
            if kind != "blob" or mode not in {"100644", "100755"}:
                return FetchedFile(problem="not a regular file")
            used, _ = await asyncio.to_thread(measure, trees.folder)
            try:
                data = await trees.git(
                    "cat-file",
                    "blob",
                    blob,
                    cap=max_bytes,
                    watch_bytes=used + max_bytes + _GIT_OVERHEAD,
                )
            except OutputTooBigError, RepositoryTooLargeError:
                return FetchedFile(problem=f"larger than {max_bytes} bytes")
            if data.code:
                raise failure(data.stderr, ssh=trees.ssh)
            return FetchedFile(data=bytes(data.stdout))

    async def read_files(
        self,
        repository: RepositoryUrl,
        commit_sha: str,
        paths: Sequence[str],
        *,
        max_bytes: int,
        refs: Sequence[str] = (),
        credential: Credential | None = None,
    ) -> dict[str, FetchedFile]:
        """Implement ``RepositoryFiles.read_files``: the trees, then each file's blob on its own.

        Under one of the imports' ``fetch_slots``. One ``ls-tree`` names every path's entry; a
        regular file's blob is read with ``cat-file``, capped at ``max_bytes`` (a bigger one is
        cut off while it downloads and reported, the others are still read). A symlink is
        followed one hop to a regular file inside the repository (its target's text under the
        link's path); a link that leads out, to a link, a folder or nothing is reported.

        Args:
            repository: The repository.
            commit_sha: The pinned commit.
            paths: Literal repository paths.
            max_bytes: The most one file may be.
            refs: Full ref names to try when a bare SHA is refused.
            credential: The library's credential, if any.

        Returns:
            What was found, by path; a path the commit does not have is left out.
        """
        literal = [f":(literal){p}" for p in paths if p and p.isprintable()]
        if not literal:
            return {}
        async with self._trees(repository, commit_sha, refs, credential, imports=True) as trees:
            entries = await tree_entries(trees, commit_sha, literal)
            found: dict[str, FetchedFile] = {}
            for path in paths:
                entry = entries.get(path)
                if entry is None:
                    continue
                mode, blob = entry
                if mode == _LINK_MODE:
                    target = await link_target(trees, commit_sha, path, blob)
                    if isinstance(target, FetchedFile):
                        found[path] = target
                        continue
                    mode, blob = target
                if mode not in _FILE_MODES:
                    found[path] = FetchedFile(
                        problem="not a regular file", code=ProblemCode.NOT_A_FILE
                    )
                    continue
                found[path] = await read_blob(trees, blob, max_bytes)
            return found

    @asynccontextmanager
    async def _trees(
        self,
        repository: RepositoryUrl,
        commit_sha: str,
        refs: Sequence[str],
        credential: Credential | None,
        *,
        imports: bool = False,
    ) -> AsyncGenerator[Trees]:
        """Hold a slot and fetch the commit and its trees, no blob, into a fresh folder.

        A preview slot, or with ``imports`` one of the imports' ``fetch_slots``.

        Args:
            repository: The repository.
            commit_sha: The full SHA of the commit.
            refs: Full ref names to try when a bare SHA is refused.
            credential: The library's credential, if any.
            imports: Take an import's fetch slot instead of a preview slot.

        Yields:
            The fetched folder (removed afterwards) and how to run git in it.

        Raises:
            InvalidRepositoryUrlError: The URL, the SHA or a ref could be read as a git option.
        """
        if (
            repository.url.startswith("-")
            or not repository.url.isprintable()
            or not _COMMIT.fullmatch(commit_sha)
            or not all(valid_ref(ref) for ref in refs)
        ):
            raise InvalidRepositoryUrlError(UrlProblem.GIT_OPTION)
        async with self.fetch_slots if imports else self._preview_slot():
            if self.work_root is not None:
                await asyncio.to_thread(self.work_root.mkdir, parents=True, exist_ok=True)
            folder = Path(await asyncio.to_thread(make_folder, self.work_root))
            try:
                url = repository.url
                deadline = asyncio.get_running_loop().time() + self.fetch_timeout
                git = self._stepper(folder, url, deadline, Auth.of(repository, credential))
                ssh = repository_url_is_ssh(url)
                await prepare(git, folder, url, "", ssh=ssh)
                await fetch_commit(git, commit_sha, refs, ssh=ssh)
                yield Trees(git=git, ssh=ssh, folder=folder, deadline=deadline)
            finally:
                shutil.rmtree(folder, ignore_errors=True)

    @asynccontextmanager
    async def _preview_slot(self) -> AsyncGenerator[None]:
        """Hold a preview slot; ``PreviewBusyError`` when none is free within ``preview_wait``.

        Yields:
            Nothing; the slot is held until the block ends.

        Raises:
            PreviewBusyError: No slot was free in time.
        """
        try:
            async with asyncio.timeout(self.preview_wait):
                await self.preview_slots.acquire()
        except TimeoutError:
            raise PreviewBusyError(retry_after=math.ceil(self.preview_wait)) from None
        try:
            yield
        finally:
            self.preview_slots.release()
