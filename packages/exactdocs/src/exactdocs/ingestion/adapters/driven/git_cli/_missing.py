"""``MissingGit``: stands in for ``GitCli`` when there is no ``git``."""

from collections.abc import Sequence
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass
from pathlib import Path
from typing import Never

from exactdocs.ingestion.adapters.driven.git_cli._refusals import git_missing, no_git
from exactdocs.ingestion.errors import GitNotInstalledError
from exactdocs.ingestion.models import Credential, FetchedFile, PathSelection, RepositoryUrl


@dataclass(frozen=True, slots=True, kw_only=True)
class MissingGit:
    """Stands in for ``GitCli`` when there is no ``git``: every use says what to install."""

    async def list_refs(
        self,
        repository: RepositoryUrl,
        *patterns: str,
        credential: Credential | None = None,
    ) -> Never:
        """Refuse with ``GitNotInstalledError``.

        Args:
            repository: The repository.
            *patterns: Ref patterns.
            credential: The library's credential, if any.

        Raises:
            GitNotInstalledError: Always.
        """
        del repository, patterns, credential
        raise GitNotInstalledError

    async def host_key_fingerprint(self, repository: RepositoryUrl) -> Never:
        """Refuse with ``GitNotInstalledError``.

        Args:
            repository: The repository.

        Raises:
            GitNotInstalledError: Always.
        """
        del repository
        raise GitNotInstalledError

    def fetch(
        self,
        repository: RepositoryUrl,
        commit_sha: str,
        selection: PathSelection,
        *,
        refs: Sequence[str] = (),
        credential: Credential | None = None,
    ) -> AbstractAsyncContextManager[Path]:
        """Refuse with ``GitNotInstalledError``.

        Args:
            repository: The repository.
            commit_sha: The commit.
            selection: Which files to check out.
            refs: Full ref names.
            credential: The library's credential, if any.

        Returns:
            A context manager that raises ``GitNotInstalledError`` when entered.
        """
        del repository, commit_sha, selection, refs, credential
        return no_git()

    async def list_files(
        self,
        repository: RepositoryUrl,
        commit_sha: str,
        *,
        refs: Sequence[str] = (),
        credential: Credential | None = None,
    ) -> Never:
        """Refuse with ``GitNotInstalledError``.

        Args:
            repository: The repository.
            commit_sha: The commit.
            refs: Full ref names.
            credential: The library's credential, if any.

        Raises:
            GitNotInstalledError: Always.
        """
        del repository, commit_sha, refs, credential
        raise GitNotInstalledError

    async def read_file(
        self,
        repository: RepositoryUrl,
        commit_sha: str,
        path: str,
        *,
        max_bytes: int,
        refs: Sequence[str] = (),
        credential: Credential | None = None,
    ) -> Never:
        """Refuse with ``GitNotInstalledError``.

        Args:
            repository: The repository.
            commit_sha: The commit.
            path: A root file name.
            max_bytes: The most the file may be.
            refs: Full ref names.
            credential: The library's credential, if any.

        Raises:
            GitNotInstalledError: Always.
        """
        del repository, commit_sha, path, max_bytes, refs, credential
        raise GitNotInstalledError

    async def renames(
        self,
        repository: RepositoryUrl,
        old_sha: str,
        new_sha: str,
        *,
        refs: Sequence[str] = (),
        credential: Credential | None = None,
    ) -> Never:
        """Refuse with ``GitNotInstalledError``.

        Args:
            repository: The repository.
            old_sha: The older commit.
            new_sha: The newer commit.
            refs: Full ref names.
            credential: The library's credential, if any.

        Raises:
            GitNotInstalledError: Always.
        """
        del repository, old_sha, new_sha, refs, credential
        raise GitNotInstalledError

    def fetch_files(
        self,
        repository: RepositoryUrl,
        commit_sha: str,
        paths: Sequence[str],
        *,
        max_bytes: int,
        refs: Sequence[str] = (),
        credential: Credential | None = None,
    ) -> AbstractAsyncContextManager[Path]:
        """Refuse with ``GitNotInstalledError``.

        Args:
            repository: The repository.
            commit_sha: The commit.
            paths: Literal repository paths.
            max_bytes: The most bytes the files may add up to.
            refs: Full ref names.
            credential: The library's credential, if any.

        Returns:
            A context manager that raises ``GitNotInstalledError`` when entered.
        """
        del repository, commit_sha, paths, max_bytes, refs, credential
        return no_git()

    def left_out(self, folder: Path) -> tuple[str, ...]:
        """Nothing: no fetch ever opens a folder.

        Args:
            folder: A fetch folder.

        Returns:
            No path.
        """
        del folder
        return ()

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
        """Refuse with ``GitNotInstalledError``.

        Args:
            repository: The repository.
            commit_sha: The pinned commit.
            paths: Literal repository paths.
            max_bytes: The most one file may be.
            refs: Full ref names to try when a bare SHA is refused.
            credential: The library's credential, if any.

        Returns:
            Never: ``git_missing`` raises.
        """
        del repository, commit_sha, paths, max_bytes, refs, credential
        return await git_missing()
