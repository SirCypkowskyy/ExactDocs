"""``GitHubAppGit``: git, given a token the GitHub App issued in place of the library's IDs."""

from collections.abc import AsyncGenerator, Callable, Mapping, Sequence
from contextlib import AbstractAsyncContextManager, AsyncExitStack, asynccontextmanager
from dataclasses import dataclass
from pathlib import Path

from exactdocs.ingestion.adapters.driven.github_app._confirmed import confirmed_read
from exactdocs.ingestion.models import (
    Credential,
    FetchedFile,
    GitRename,
    PathSelection,
    RemoteRefs,
    RepositoryUrl,
)
from exactdocs.ingestion.ports.driven import GitHubApp, GitPorts


@dataclass(frozen=True, slots=True, kw_only=True)
class GitHubAppGit:
    """Implements every git port over another one; the app's reads are confirmed."""

    git: GitPorts
    """Runs git."""
    app: GitHubApp
    """Issues the tokens."""

    async def list_refs(
        self,
        repository: RepositoryUrl,
        *patterns: str,
        credential: Credential | None = None,
    ) -> RemoteRefs:
        """List the remote's refs, as ``GitRemote.list_refs``.

        Args:
            repository: The repository.
            *patterns: Ref patterns; every ref when empty.
            credential: The library's credential, if any.

        Returns:
            The refs found.
        """
        return await confirmed_read(
            self.app,
            repository,
            credential,
            lambda url, secret: self.git.list_refs(url, *patterns, credential=secret),
        )

    async def host_key_fingerprint(self, repository: RepositoryUrl) -> str | None:
        """Return the remembered SSH host key, as ``GitRemote.host_key_fingerprint``.

        Args:
            repository: The repository.

        Returns:
            The fingerprint, or ``None``.
        """
        return await self.git.host_key_fingerprint(repository)

    def fetch(
        self,
        repository: RepositoryUrl,
        commit_sha: str,
        selection: PathSelection,
        *,
        refs: Sequence[str] = (),
        credential: Credential | None = None,
    ) -> AbstractAsyncContextManager[Path]:
        """Check out a commit's selected files, as ``GitGateway.fetch``.

        Args:
            repository: The repository.
            commit_sha: The commit.
            selection: Which files to check out.
            refs: Full ref names to try when a bare SHA is refused.
            credential: The library's credential, if any.

        Returns:
            An async context manager that yields the folder.
        """
        return self._opened(
            repository,
            credential,
            lambda url, secret: self.git.fetch(
                url, commit_sha, selection, refs=refs, credential=secret
            ),
        )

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
        """Check out exactly these paths, as ``GitGateway.fetch_files``.

        Args:
            repository: The repository.
            commit_sha: The commit.
            paths: Literal repository paths.
            max_bytes: The most bytes the download may bring in.
            refs: Full ref names to try when a bare SHA is refused.
            credential: The library's credential, if any.

        Returns:
            An async context manager that yields the folder.
        """
        return self._opened(
            repository,
            credential,
            lambda url, secret: self.git.fetch_files(
                url, commit_sha, paths, max_bytes=max_bytes, refs=refs, credential=secret
            ),
        )

    @asynccontextmanager
    async def _opened(
        self,
        repository: RepositoryUrl,
        credential: Credential | None,
        fetch: Callable[[RepositoryUrl, Credential | None], AbstractAsyncContextManager[Path]],
    ) -> AsyncGenerator[Path]:
        """Open a fetch folder; only opening it is tried again, never what the caller does in it.

        Args:
            repository: The library's repository.
            credential: Its credential, if any.
            fetch: Fetches from an address with a credential.

        Yields:
            The folder.
        """
        async with AsyncExitStack() as stack:

            async def enter(url: RepositoryUrl, secret: Credential | None) -> Path:
                """Open the folder, after closing one that turned out to be another repository's.

                Args:
                    url: The repository's address.
                    secret: The credential.

                Returns:
                    The folder.
                """
                await stack.aclose()
                return await stack.enter_async_context(fetch(url, secret))

            yield await confirmed_read(self.app, repository, credential, enter)

    def left_out(self, folder: Path) -> Sequence[str]:
        """The paths a fetch could not keep.

        Args:
            folder: A fetch folder still open.

        Returns:
            The paths.
        """
        return self.git.left_out(folder)

    async def list_files(
        self,
        repository: RepositoryUrl,
        commit_sha: str,
        *,
        refs: Sequence[str] = (),
        credential: Credential | None = None,
    ) -> Sequence[str]:
        """List a commit's files, as ``RepositoryTree.list_files``.

        Args:
            repository: The repository.
            commit_sha: The commit.
            refs: Full ref names to try when a bare SHA is refused.
            credential: The library's credential, if any.

        Returns:
            Every file's path.
        """
        return await confirmed_read(
            self.app,
            repository,
            credential,
            lambda url, secret: self.git.list_files(url, commit_sha, refs=refs, credential=secret),
        )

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
        """Read one root file, as ``RepositoryTree.read_file``.

        Args:
            repository: The repository.
            commit_sha: The commit.
            path: A file name at the repository's root.
            max_bytes: The most the file may be.
            refs: Full ref names to try when a bare SHA is refused.
            credential: The library's credential, if any.

        Returns:
            The file's bytes, or why it was not read.
        """
        return await confirmed_read(
            self.app,
            repository,
            credential,
            lambda url, secret: self.git.read_file(
                url, commit_sha, path, max_bytes=max_bytes, refs=refs, credential=secret
            ),
        )

    async def read_files(
        self,
        repository: RepositoryUrl,
        commit_sha: str,
        paths: Sequence[str],
        *,
        max_bytes: int,
        refs: Sequence[str] = (),
        credential: Credential | None = None,
    ) -> Mapping[str, FetchedFile]:
        """Read a few files by path, as ``RepositoryFiles.read_files``.

        Args:
            repository: The repository.
            commit_sha: The commit.
            paths: Literal repository paths.
            max_bytes: The most one file may be.
            refs: Full ref names to try when a bare SHA is refused.
            credential: The library's credential, if any.

        Returns:
            What was found, by path.
        """
        return await confirmed_read(
            self.app,
            repository,
            credential,
            lambda url, secret: self.git.read_files(
                url, commit_sha, paths, max_bytes=max_bytes, refs=refs, credential=secret
            ),
        )

    async def renames(
        self,
        repository: RepositoryUrl,
        old_sha: str,
        new_sha: str,
        *,
        refs: Sequence[str] = (),
        credential: Credential | None = None,
    ) -> Sequence[GitRename]:
        """Find the files moved between two commits, as ``RenameSource.renames``.

        Args:
            repository: The repository.
            old_sha: The commit the version served before.
            new_sha: The commit it serves now.
            refs: Full ref names to try when a bare SHA is refused.
            credential: The library's credential, if any.

        Returns:
            Each rename.
        """
        return await confirmed_read(
            self.app,
            repository,
            credential,
            lambda url, secret: self.git.renames(
                url, old_sha, new_sha, refs=refs, credential=secret
            ),
        )
