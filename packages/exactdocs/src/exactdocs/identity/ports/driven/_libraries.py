"""Who holds which role on which library, which are private, and the access log."""

from collections.abc import Collection
from typing import Protocol

from exactdocs.identity.models import (
    AccessEvent,
    AccessLogFilter,
    AccountId,
    LibraryGrant,
    SubjectKind,
)
from exactdocs_kernel import Sort, SortValue


class PrivateLibraries(Protocol):
    """Which libraries are private (ingestion stores a token or deploy key for them).

    Ingestion tells identity (``MarkLibraryPrivate``) before it stores a credential, so a role
    rule for every library never reaches a private library, even for a moment.
    """

    async def set_private(self, library: str, *, private: bool) -> None:
        """Note whether a library is private.

        Args:
            library: The library ID, lower-case.
            private: Whether it is.
        """
        ...

    async def private_among(self, libraries: Collection[str]) -> frozenset[str]:
        """Return the private libraries among these.

        Args:
            libraries: Library IDs, lower-case.

        Returns:
            The private ones, lower-case.
        """
        ...


class LibraryGrantRepository(Protocol):
    """Who holds which role on which library."""

    async def matching(
        self, libraries: Collection[str], *, account_id: AccountId, groups: frozenset[str]
    ) -> list[LibraryGrant]:
        """Return the grants on these libraries that apply to an account or one of its groups.

        Args:
            libraries: Library IDs, lower-case.
            account_id: The account.
            groups: The account's groups.

        Returns:
            The grants to the account itself and to each of its groups.
        """
        ...

    async def for_library(self, library: str) -> list[LibraryGrant]:
        """Return every grant on a library.

        Args:
            library: The library ID, lower-case.

        Returns:
            The grants, users first, each kind by subject.
        """
        ...

    async def get(self, library: str, kind: SubjectKind, subject: str) -> LibraryGrant | None:
        """Return the grant of one user or group on a library, or ``None``.

        Args:
            library: The library ID, lower-case.
            kind: Whether ``subject`` is an account ID or a group name.
            subject: The account ID or the group name.

        Returns:
            The grant, or ``None``.
        """
        ...

    async def put(self, grant: LibraryGrant) -> None:
        """Store a grant, replacing the role the subject had on the library.

        Args:
            grant: The grant.
        """
        ...

    async def remove(self, library: str, kind: SubjectKind, subject: str) -> bool:
        """Delete one grant.

        Args:
            library: The library ID, lower-case.
            kind: Whether ``subject`` is an account ID or a group name.
            subject: The account ID or the group name.

        Returns:
            ``False`` when there was no such grant.
        """
        ...

    async def claim(self, library: str, account_id: AccountId) -> None:
        """Replace every grant on a library by the creator's, in one step.

        Args:
            library: The library ID, lower-case.
            account_id: The creator.
        """
        ...

    async def transfer(self, library: str, account_id: AccountId) -> list[AccountId]:
        """Make the account the library's creator in one step; the creators before become admins.

        The account's earlier grant on the library, if any, is replaced.

        Args:
            library: The library ID, lower-case.
            account_id: The new creator.

        Returns:
            The accounts that were the library's creator before (none for a library that had
            no creator).
        """
        ...

    async def clear(self, library: str) -> None:
        """Delete every grant on a library.

        Args:
            library: The library ID, lower-case.
        """
        ...


class AccessLog(Protocol):
    """The access log: grants, revocations, ownership transfers and deletions (append-only)."""

    async def record(self, event: AccessEvent) -> None:
        """Append an event.

        Args:
            event: What changed, by whom and when.
        """
        ...

    async def search(
        self,
        where: AccessLogFilter,
        *,
        sort: Sort,
        after: tuple[SortValue, str] | None,
        limit: int,
        offset: int = 0,
    ) -> list[AccessEvent]:
        """Return the events that match, in ``sort`` order, after the ``after`` key.

        The order is the sort field's value (``AccessEvent.sort_value``), then the ID, both in
        the sort's direction.

        Args:
            where: Which events.
            sort: The order (a field of ``ACCESS_LOG_SORT_FIELDS``).
            after: The sort value and ID of the last event of the previous page; ``None``
                starts at the first.
            limit: Most events returned.
            offset: How many of the matching events in order (after ``after``) to skip first.

        Returns:
            Up to ``limit`` events, in order.
        """
        ...

    async def count(self, where: AccessLogFilter) -> int:
        """Count the events that match.

        Args:
            where: Which events.

        Returns:
            How many there are.
        """
        ...
