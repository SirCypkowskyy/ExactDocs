"""The repository a library follows: refs, files, source, credential and schedule."""

from collections.abc import Sequence
from typing import Protocol

from exactdocs.ingestion.models import (
    AutoSync,
    Credential,
    FetchedFile,
    GitRename,
    ImportedRef,
    ImportSource,
    RemoteRefs,
    RepositoryUrl,
)


class GitRemote(Protocol):
    """Talk to a remote git repository (the system ``git``; no hosting APIs)."""

    async def list_refs(
        self,
        repository: RepositoryUrl,
        *patterns: str,
        credential: Credential | None = None,
    ) -> RemoteRefs:
        """List the remote's refs (``git ls-remote``), narrowed by ref patterns such as ``HEAD``.

        Never prompts. ``credential`` is offered to the repository's own host only (never in the
        URL or the command line). Raises ``NotAGitRepositoryError``,
        ``RepositoryUnreachableError`` (including a timeout), ``RepositoryAuthRequiredError`` or
        ``HostKeyChangedError``.

        Args:
            repository: The repository.
            *patterns: Ref patterns to list (``HEAD``, ``refs/tags/*``...); every ref when empty.
            credential: The library's credential, if any.

        Returns:
            The refs found, with the default branch when ``HEAD`` was asked for.
        """
        ...

    async def host_key_fingerprint(self, repository: RepositoryUrl) -> str | None:
        """Return the ``SHA256:...`` fingerprint of the SSH host key remembered for the host.

        ``None`` for a URL that is not SSH, or when no key is known (yet).

        Args:
            repository: The repository.

        Returns:
            The fingerprint, or ``None``.
        """
        ...


class RepositoryTree(Protocol):
    """Look at one commit's tree, and at most one small file of it, without a checkout.

    Both methods run apart from imports (preview slots, never ``GitGateway`` fetch slots), so a
    preview or an add never waits for a long import, and wait a bounded time for a slot.
    """

    async def list_files(
        self,
        repository: RepositoryUrl,
        commit_sha: str,
        *,
        refs: Sequence[str] = (),
        credential: Credential | None = None,
    ) -> Sequence[str]:
        """Return the repository-relative path of every file in the commit's tree.

        Only the commit and its trees are fetched (``--filter=blob:none``, depth 1), never a
        blob, and nothing is checked out. The paths are untrusted text from the repository
        (lossy-decoded, any characters). ``refs`` and ``credential`` are as in ``GitGateway.fetch``.
        Raises what ``GitGateway.fetch`` raises, ``TreeTooLargeError`` for a listing over the
        output cap and ``PreviewBusyError`` when no preview slot frees up in time.

        Args:
            repository: The repository.
            commit_sha: The full SHA of the commit.
            refs: Full ref names to try when a bare SHA is refused.
            credential: The library's credential, if any.

        Returns:
            Every file's path, folders left out.
        """
        ...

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
        """Read one file at the root of the commit (``path`` is a plain name) by itself.

        The trees are fetched as by ``list_files``, then only that file's blob. A missing file
        is an empty ``FetchedFile``; one that is not a regular file (a link, a folder) or is
        larger than ``max_bytes`` has a ``problem`` and no data (a larger one is cut off while
        it downloads). Raises what ``list_files`` raises.

        Args:
            repository: The repository.
            commit_sha: The full SHA of the commit.
            path: A file name at the repository's root.
            max_bytes: The most the file may be.
            refs: Full ref names to try when a bare SHA is refused.
            credential: The library's credential, if any.

        Returns:
            The file's bytes, or why it was not read.
        """
        ...


class LibrarySources(Protocol):
    """Where a library's articles come from (the catalog, in ingestion's words)."""

    async def imported_versions(self, library: str) -> Sequence[ImportedRef]:
        """Return the library's versions (ref, kind, commit SHA); raises ``NotFoundError``.

        ``library`` is a canonical (lower-case) ID.

        Args:
            library: The library ID.

        Returns:
            Every imported version.
        """
        ...

    async def get(self, library: str) -> ImportSource:
        """Return the repository and path selection of a library; raises when it is unknown.

        Args:
            library: The library ID.

        Returns:
            Where the library's articles come from and how they are selected, tagged and cut.
        """
        ...

    async def renames_of(self, library: str, ref: str) -> Sequence[GitRename]:
        """Return the rename map the version serves now (empty when it has none or is unknown).

        Args:
            library: The library ID.
            ref: The version's ref.

        Returns:
            The renames, old path to new path.
        """
        ...


class CredentialVault(Protocol):
    """Where the credentials of private libraries are kept (encrypted at rest)."""

    async def save(self, library: str, scope: str, credential: Credential) -> None:
        """Store the library's credential for ``scope`` (``RepositoryUrl.credential_scope``).

        Args:
            library: The library ID.
            scope: Where the credential may be offered.
            credential: The token or deploy key.
        """
        ...

    async def load(self, library: str, scope: str) -> Credential | None:
        """Return the library's credential, or ``None`` when it has none.

        Raises ``CredentialsRequiredError`` when one is stored but cannot be read (the secret
        key is not the one it was sealed with) or was stored for another ``scope``.

        Args:
            library: The library ID.
            scope: The library's ``credential_scope`` now.

        Returns:
            The credential, or ``None``.
        """
        ...

    async def delete(self, library: str) -> None:
        """Forget the library's credential (nothing happens when it has none).

        Args:
            library: The library ID.
        """
        ...

    async def has(self, library: str) -> bool:
        """Whether the library has a stored credential (without opening it).

        Args:
            library: The library ID.

        Returns:
            True when one is stored, readable or not.
        """
        ...


class AutoSyncStore(Protocol):
    """Where the libraries' scheduled checks are kept (``AutoSync``, one per library)."""

    async def get(self, library: str) -> AutoSync | None:
        """Return the library's schedule, or ``None`` when it is not checked on its own.

        Args:
            library: The library ID.

        Returns:
            The schedule, or ``None``.
        """
        ...

    async def save(self, auto_sync: AutoSync) -> None:
        """Store the schedule, replacing the library's earlier one.

        Args:
            auto_sync: The schedule.
        """
        ...

    async def record_check(self, read: AutoSync, checked: AutoSync) -> bool:
        """Store a check's result if the schedule is still the one it read; say whether it was.

        ``checked``'s ``checked_at`` and ``last_error`` are stored in one atomic step only when
        the stored ``revision`` and ``checked_at`` are ``read``'s: a schedule saved or removed
        meanwhile is left alone.

        Args:
            read: The schedule as the check read it.
            checked: The same schedule with the check's result.

        Returns:
            True when the result was stored.
        """
        ...

    async def delete(self, library: str) -> None:
        """Forget the library's schedule (nothing happens when it has none).

        Args:
            library: The library ID.
        """
        ...

    async def list_all(self) -> Sequence[AutoSync]:
        """Return every stored schedule, by library.

        Returns:
            The schedules.
        """
        ...


class ScheduleSwitch(Protocol):
    """Turns the scheduled check's tick on or off: with no schedule, nothing is written."""

    async def turn(self, *, on: bool) -> None:
        """Make the tick run (``on``) or stop; best effort, never raises.

        The worker sets it again from the stored schedules when it starts.

        Args:
            on: True makes the tick run, False stops it.
        """
        ...
