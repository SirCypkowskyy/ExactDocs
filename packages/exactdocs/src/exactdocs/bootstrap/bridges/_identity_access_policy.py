"""Catalog, ingestion and retrieval ask identity for library roles."""

from collections.abc import Callable, Collection
from dataclasses import dataclass

from exactdocs.catalog.models import Access as CatalogAccess
from exactdocs.identity.dtos import (
    ApiTokenIdentity,
    ClaimLibraryCommand,
    DropLibraryGrantsCommand,
    ExternalTokenIdentity,
    LibraryCreationQuery,
    LibraryRolesQuery,
    MarkLibraryPrivateCommand,
)
from exactdocs.identity.models import LibraryRole
from exactdocs.identity.ports.driving import (
    CanCreateLibrary,
    ClaimLibrary,
    DropLibraryGrants,
    MarkLibraryPrivate,
    ResolveLibraryRoles,
)
from exactdocs.ingestion.models import Access as IngestionAccess
from exactdocs.retrieval.models import Access as RetrievalAccess


@dataclass(frozen=True, slots=True, kw_only=True)
class IdentityAccessPolicy:
    """Implements the ``AccessPolicy`` ports of catalog, ingestion and retrieval with identity.

    The caller is whoever ``caller`` names (the account of the request: its session or API token).
    Nobody named means the work is the instance's own (the command line, a stdio MCP process, a
    scheduled check, a job): it is not subject to library roles. Each domain's ``Access`` enum
    takes the identity role's name as its value, so one class serves all three.
    """

    can_create_library: CanCreateLibrary
    """Identity instance-wide creation permission."""
    resolve_library_roles: ResolveLibraryRoles
    """Identity's effective role of an account on libraries."""
    claim_library: ClaimLibrary
    """Identity's record of a library's creator."""
    drop_library_grants: DropLibraryGrants
    """Identity's drop of every grant on a removed library."""
    mark_library_private: MarkLibraryPrivate
    """Identity's note of which libraries are private, for role rules."""
    caller: Callable[[], str | None]
    """The account ID of the current request; ``None`` when no person made it."""
    external_identity: Callable[[], ExternalTokenIdentity | None] | None = None
    """The verified OAuth caller, when this request carries one."""

    api_identity: Callable[[], ApiTokenIdentity | None] | None = None
    """The verified API credential and its optional library selection."""

    def _selected(self, library: str) -> bool:
        """Check the current credential's library selection.

        Args:
            library: The library ID.

        Returns:
            Whether the credential includes the library; scopes never grant a user role.
        """
        identity = None if self.api_identity is None else self.api_identity()
        return (
            identity is None
            or identity.library_ids is None
            or library.casefold() in identity.library_ids
        )

    async def can_create(self, library: str | None = None) -> bool:
        """Resolve creation permission for the caller, preserving internal process access.

        Args:
            library: Proposed ID when known; scoped credentials deny an unknown ID.

        Returns:
            True for internal work or an authorized authenticated creator.
        """
        identity = None if self.api_identity is None else self.api_identity()
        if (
            identity is not None
            and identity.library_ids is not None
            and (library is None or not self._selected(library))
        ):
            return False
        account = self.caller()
        if account is None:
            return True
        return await self.can_create_library(
            LibraryCreationQuery(
                account_id=account,
                external_identity=None
                if self.external_identity is None
                else self.external_identity(),
            )
        )

    async def allows(
        self, library: str, access: CatalogAccess | IngestionAccess | RetrievalAccess
    ) -> bool:
        """Tell whether the caller's effective role on the library is ``access`` or higher.

        Args:
            library: The library ID, any case.
            access: The role the action needs (a domain's ``Access``).

        Returns:
            ``True`` for work no person started, else whether the role is high enough.
        """
        if not self._selected(library):
            return False
        account = self.caller()
        if account is None:
            return True
        found = await self.resolve_library_roles(
            LibraryRolesQuery(
                account_id=account,
                libraries=[library],
                external_identity=None
                if self.external_identity is None
                else self.external_identity(),
            )
        )
        return found.allows(library, LibraryRole(access.value))

    async def readable(self, libraries: Collection[str]) -> frozenset[str]:
        """Return the libraries the caller holds any role on.

        Args:
            libraries: Library IDs.

        Returns:
            The lower-case IDs among them the caller may read.
        """
        account = self.caller()
        if account is None:
            return frozenset(library.casefold() for library in libraries)
        found = await self.resolve_library_roles(
            LibraryRolesQuery(
                account_id=account,
                libraries=list(libraries),
                external_identity=None
                if self.external_identity is None
                else self.external_identity(),
            )
        )
        return frozenset(library for library in found.roles if self._selected(library))

    async def set_private(self, library: str, *, private: bool) -> None:
        """Tell identity whether the library is private, whoever stores its credential.

        Args:
            library: The library ID.
            private: Whether a credential is stored for it.
        """
        await self.mark_library_private(MarkLibraryPrivateCommand(library=library, private=private))

    async def claim(self, library: str) -> None:
        """Make the caller, if there is one, the creator of the library just created.

        Args:
            library: The library ID.
        """
        account = self.caller()
        if account is not None:
            await self.claim_library(ClaimLibraryCommand(account_id=account, library=library))

    async def forget(self, library: str) -> None:
        """Drop every grant on a library that was removed, and log who removed it.

        Args:
            library: The library ID.
        """
        await self.drop_library_grants(
            DropLibraryGrantsCommand(library=library, actor_id=self.caller())
        )
