"""What an account may do with libraries, their grants, ownership and access log."""

from typing import Protocol

from exactdocs.identity.dtos import (
    AccessLogPage,
    ClaimLibraryCommand,
    DropLibraryGrantsCommand,
    GrantLibraryRoleCommand,
    LibraryCreationQuery,
    LibraryGrantList,
    LibraryGrants,
    LibraryRoles,
    LibraryRolesQuery,
    ListAccessLogQuery,
    ListLibraryAccessLogQuery,
    ListLibraryGrantsQuery,
    MarkLibraryPrivateCommand,
    RevokeLibraryRoleCommand,
    TransferLibraryCommand,
)


class ResolveLibraryRoles(Protocol):
    """Tell what an account may do with libraries: the highest role granted to it or its groups.

    An instance operator (role ``admin``) is ``creator`` of every library; a disabled or unknown
    account has no role.
    """

    async def __call__(self, query: LibraryRolesQuery) -> LibraryRoles:
        """Run the use case.

        Args:
            query: The account and the libraries.

        Returns:
            Its role on each library it has one on.
        """
        ...


class ClaimLibrary(Protocol):
    """Make an account the creator of a new library, dropping any grant left on its ID."""

    async def __call__(self, command: ClaimLibraryCommand) -> None:
        """Run the use case.

        Args:
            command: The account and the library.
        """
        ...


class DropLibraryGrants(Protocol):
    """Drop every grant on a library that was removed."""

    async def __call__(self, command: DropLibraryGrantsCommand) -> None:
        """Run the use case.

        Args:
            command: The library.
        """
        ...


class MarkLibraryPrivate(Protocol):
    """Note whether a library is private (ingestion stores a credential for it)."""

    async def __call__(self, command: MarkLibraryPrivateCommand) -> None:
        """Run the use case.

        Args:
            command: The library and whether it is private.
        """
        ...


class GrantLibraryRole(Protocol):
    """Give a user or a group a role on a library.

    Needs the ``admin`` role on it, and the ``creator`` role to give ``admin`` or to change an
    ``admin``'s role (``LibraryRoleRequiredError``). ``UnknownAccountError`` for a username
    nobody has.
    """

    async def __call__(self, command: GrantLibraryRoleCommand) -> LibraryGrants:
        """Run the use case.

        Args:
            command: The caller, the library, whom to give a role and which.

        Returns:
            The library's grants now.
        """
        ...


class RevokeLibraryRole(Protocol):
    """Take a role away from a user or a group; the creator's role stays.

    Needs the ``admin`` role, and the ``creator`` role to take an ``admin``'s. Raises
    ``UnknownGrantError`` when there is no such grant.
    """

    async def __call__(self, command: RevokeLibraryRoleCommand) -> LibraryGrants:
        """Run the use case.

        Args:
            command: The caller, the library and whose role goes.

        Returns:
            The library's grants now.
        """
        ...


class TransferLibrary(Protocol):
    """Hand a library over to another user: they become its creator, the creator an ``admin``.

    Only the library's ``creator`` (or an operator) may (``LibraryRoleRequiredError``).
    ``UnknownAccountError`` for a username nobody has, ``InvalidGrantError`` when the user is
    already its creator.
    """

    async def __call__(self, command: TransferLibraryCommand) -> LibraryGrants:
        """Run the use case.

        Args:
            command: The caller, the library and the new creator's username.

        Returns:
            The library's grants now.
        """
        ...


class ListLibraryGrants(Protocol):
    """List who holds a role on a library; needs the ``admin`` role on it."""

    async def __call__(self, query: ListLibraryGrantsQuery) -> LibraryGrantList:
        """Run the use case.

        Args:
            query: The caller, the library, the filters, the sort and the page.

        Returns:
            A page of the grants.
        """
        ...


class ListLibraryAccessLog(Protocol):
    """Read one library's access log, newest first; needs the ``admin`` role on it.

    An instance operator sees every event recorded under the library's ID; anyone else only the
    events since the library was last removed (a library created again under an old ID does not
    show who had access to the one before).
    """

    async def __call__(self, query: ListLibraryAccessLogQuery) -> AccessLogPage:
        """Run the use case.

        Args:
            query: The caller, the library, the filters and the page.

        Returns:
            A page of the events.
        """
        ...


class ListAccessLog(Protocol):
    """Read the access log of every library, removed ones included; instance operators only."""

    async def __call__(self, query: ListAccessLogQuery) -> AccessLogPage:
        """Run the use case.

        Args:
            query: The caller, the filters and the page.

        Returns:
            A page of the events.
        """
        ...


class CanCreateLibrary(Protocol):
    """Resolve the instance-wide library creation permission."""

    async def __call__(self, query: LibraryCreationQuery) -> bool:
        """Resolve the permission from current authenticated identity state.

        Args:
            query: The caller and optional verified OAuth identity.

        Returns:
            Whether the caller may create a library.
        """
        ...
