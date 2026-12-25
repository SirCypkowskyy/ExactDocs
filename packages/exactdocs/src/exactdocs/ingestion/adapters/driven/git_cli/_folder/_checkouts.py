"""``GitCheckouts``: a commit's selected files, checked out into a folder of their own."""

import asyncio
import shutil
from collections.abc import AsyncGenerator, Sequence
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from pathlib import Path

from exactdocs.ingestion.adapters.driven.git_cli._disk import make_folder
from exactdocs.ingestion.adapters.driven.git_cli._folder._commits import valid_ref
from exactdocs.ingestion.adapters.driven.git_cli._folder._sparse import literal, sparse_patterns
from exactdocs.ingestion.adapters.driven.git_cli._folder._work_tree import GitWorkTree
from exactdocs.ingestion.adapters.driven.git_cli._process._auth import Auth
from exactdocs.ingestion.constants._git import _COMMIT, _NOTHING
from exactdocs.ingestion.errors import InvalidRepositoryUrlError, UrlProblem
from exactdocs.ingestion.models import Credential, PathSelection, RepositoryUrl


@dataclass(frozen=True, slots=True, kw_only=True)
class GitCheckouts(GitWorkTree):
    """Implements ``ports.driven.GitGateway``: sparse checkouts of one commit."""

    removed: dict[Path, tuple[str, ...]] = field(
        default_factory=dict, init=False, compare=False, repr=False
    )
    """What ``left_out`` returns, per open fetch folder."""

    @asynccontextmanager
    async def fetch(
        self,
        repository: RepositoryUrl,
        commit_sha: str,
        selection: PathSelection,
        *,
        refs: Sequence[str] = (),
        credential: Credential | None = None,
    ) -> AsyncGenerator[Path]:
        """Implement ``GitGateway.fetch`` (see the module docstring).

        Args:
            repository: The repository.
            commit_sha: The full SHA of the commit to check out.
            selection: Which files to check out.
            refs: Full ref names to try when a bare SHA is refused.
            credential: The library's credential, if any.

        Yields:
            The folder with the checked-out files; it is removed afterwards.
        """
        async with self.checkout(
            repository, commit_sha, sparse_patterns(selection), refs, credential
        ) as folder:
            yield folder

    @asynccontextmanager
    async def fetch_files(
        self,
        repository: RepositoryUrl,
        commit_sha: str,
        paths: Sequence[str],
        *,
        max_bytes: int,
        refs: Sequence[str] = (),
        credential: Credential | None = None,
    ) -> AsyncGenerator[Path]:
        """Implement ``GitGateway.fetch_files``: the same checkout, but of exactly these files.

        The trees and the index of every path come first, held to ``max_fetch_bytes`` only: they
        grow with the repository, not the files (elastic/kibana's blob-less ``.git`` is 7.1 MB
        before the index of its 137,672 paths is written). Then the files are checked out under a
        watchdog limit of what is on disk by then, plus room for a second index (git writes the
        new one before it replaces the old), ``max_bytes`` twice (each file is on disk once
        checked out and once in git's pack) and room for git's own files, never more than
        ``max_fetch_bytes``, so a server cannot make a few images cost a repository.

        Args:
            repository: The repository.
            commit_sha: The full SHA of the commit to check out.
            paths: Literal repository paths.
            max_bytes: The most bytes the files may add up to.
            refs: Full ref names to try when a bare SHA is refused.
            credential: The library's credential, if any.

        Files more than ``max_bytes`` allows raise ``FilesOverBudgetError``; a fetch that goes
        over ``max_fetch_bytes`` or ``max_fetch_files`` first raises ``RepositoryTooLargeError``.

        Yields:
            The folder with the checked-out files; it is removed afterwards.
        """
        async with self.checkout(
            repository,
            commit_sha,
            [p for path in paths if (p := literal(path))] or [_NOTHING],
            refs,
            credential,
            budget=max_bytes,
        ) as folder:
            yield folder

    @asynccontextmanager
    async def checkout(
        self,
        repository: RepositoryUrl,
        commit_sha: str,
        sparse: list[str],
        refs: Sequence[str],
        credential: Credential | None,
        *,
        budget: int | None = None,
    ) -> AsyncGenerator[Path]:
        """Check out the sparse lines of the commit into a folder of its own (see ``fetch``).

        Args:
            repository: The repository.
            commit_sha: The full SHA of the commit to check out.
            sparse: Non-cone sparse-checkout lines.
            refs: Full ref names to try when a bare SHA is refused.
            credential: The library's credential, if any.
            budget: The most bytes the checked-out files may add up to, if they have a budget
                besides ``max_fetch_bytes`` (see ``fetch_files``).

        Yields:
            The folder with the checked-out files; it is removed afterwards.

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
        async with self.fetch_slots:
            if self.work_root is not None:
                await asyncio.to_thread(self.work_root.mkdir, parents=True, exist_ok=True)
            folder = Path(await asyncio.to_thread(make_folder, self.work_root))
            try:
                deadline = asyncio.get_running_loop().time() + self.fetch_timeout
                auth = Auth.of(repository, credential)
                self.removed[folder] = await self._populate(
                    folder, repository.url, commit_sha, sparse, refs, deadline, auth, budget
                )
                yield folder
            finally:
                self.removed.pop(folder, None)
                shutil.rmtree(folder, ignore_errors=True)

    def left_out(self, folder: Path) -> tuple[str, ...]:
        """Implement ``GitGateway.left_out``: the paths ``_populate`` removed from ``folder``.

        Args:
            folder: The folder of an open ``fetch`` or ``fetch_files``.

        Returns:
            The repository paths, sorted; none on a case-sensitive disk.
        """
        return self.removed.get(folder, ())
