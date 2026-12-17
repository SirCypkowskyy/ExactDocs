"""The library-role ports, built together so ``IdentityModule.build`` names one module for them."""

from dataclasses import dataclass
from typing import Self

from exactdocs.identity.ports.driven import (
    AccessLog,
    AccountRepository,
    ExternalIdentityRepository,
    LibraryGrantRepository,
    PrivateLibraries,
)
from exactdocs.identity.ports.driving import (
    ClaimLibrary,
    DropLibraryGrants,
    GrantLibraryRole,
    ListAccessLog,
    ListLibraryAccessLog,
    ListLibraryGrants,
    MarkLibraryPrivate,
    RevokeLibraryRole,
    TransferLibrary,
)
from exactdocs.identity.use_cases._libraries._access_log import (
    ListAccessLogUseCase,
    ListLibraryAccessLogUseCase,
)
from exactdocs.identity.use_cases._libraries._grants import (
    GrantLibraryRoleUseCase,
    ListLibraryGrantsUseCase,
    RevokeLibraryRoleUseCase,
    TransferLibraryUseCase,
)
from exactdocs.identity.use_cases._libraries._lifecycle import (
    ClaimLibraryUseCase,
    DropLibraryGrantsUseCase,
    MarkLibraryPrivateUseCase,
)
from exactdocs.identity.use_cases._libraries._sharing import Sharing
from exactdocs.identity.use_cases._role_rules._in_force import RoleRules
from exactdocs_kernel import Clock


@dataclass(frozen=True, slots=True, kw_only=True)
class LibraryOperations:
    """Who holds a role on a library, from its creation to its removal, and the access log."""

    claim_library: ClaimLibrary
    """Make an account the creator of a new library."""
    drop_library_grants: DropLibraryGrants
    """Drop every grant on a removed library."""
    mark_library_private: MarkLibraryPrivate
    """Note whether a library is private, which a role rule for every library leaves out."""
    grant_library_role: GrantLibraryRole
    """Give a user or a group a role on a library (library admins; creators for admins)."""
    revoke_library_role: RevokeLibraryRole
    """Take a role away from a user or a group."""
    list_library_grants: ListLibraryGrants
    """List who holds a role on a library (library admins)."""
    list_library_access_log: ListLibraryAccessLog
    """Read a library's access log (library admins)."""
    list_access_log: ListAccessLog
    """Read the access log of every library, removed ones included (operators)."""
    transfer_library: TransferLibrary
    """Hand a library over to another user (its creator only)."""

    @classmethod
    def build(
        cls,
        *,
        repository: AccountRepository,
        externals: ExternalIdentityRepository,
        library_grants: LibraryGrantRepository,
        access_log: AccessLog,
        clock: Clock,
        rules: RoleRules,
        private_libraries: PrivateLibraries | None,
    ) -> Self:
        """Build the library-role ports around the given driven adapters.

        Args:
            repository: Where accounts are stored.
            externals: The links of external identities to accounts.
            library_grants: Who holds which role on which library.
            access_log: The log of grants, revocations, ownership transfers and deletions.
            clock: The current time.
            rules: The role rules in force.
            private_libraries: Which libraries are private, which a rule for every library
                leaves out; ``None`` makes such a rule reach no library.

        Returns:
            The ports, wired.
        """
        sharing = Sharing(
            accounts=repository,
            externals=externals,
            grants=library_grants,
            log=access_log,
            clock=clock,
            rules=rules,
        )
        return cls(
            claim_library=ClaimLibraryUseCase(grants=library_grants, log=access_log, clock=clock),
            drop_library_grants=DropLibraryGrantsUseCase(
                grants=library_grants, log=access_log, clock=clock
            ),
            mark_library_private=MarkLibraryPrivateUseCase(private=private_libraries),
            grant_library_role=GrantLibraryRoleUseCase(sharing=sharing),
            revoke_library_role=RevokeLibraryRoleUseCase(sharing=sharing),
            list_library_grants=ListLibraryGrantsUseCase(sharing=sharing),
            list_library_access_log=ListLibraryAccessLogUseCase(sharing=sharing),
            list_access_log=ListAccessLogUseCase(sharing=sharing),
            transfer_library=TransferLibraryUseCase(sharing=sharing),
        )
