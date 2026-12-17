"""A library's grants from its creation to its removal."""

from dataclasses import dataclass

from exactdocs.identity.dtos import (
    ClaimLibraryCommand,
    DropLibraryGrantsCommand,
    MarkLibraryPrivateCommand,
)
from exactdocs.identity.models import (
    AccessChange,
    AccountId,
    LibraryGrant,
    LibraryRole,
    SubjectKind,
)
from exactdocs.identity.ports.driven import AccessLog, LibraryGrantRepository, PrivateLibraries
from exactdocs.identity.use_cases._libraries._events import _access_event
from exactdocs_kernel import Clock


@dataclass(frozen=True, slots=True, kw_only=True)
class ClaimLibraryUseCase:
    """Implements ``ports.driving.ClaimLibrary``."""

    grants: LibraryGrantRepository
    """Who holds which role on which library."""
    log: AccessLog
    """The access log."""
    clock: Clock
    """The current time."""

    async def __call__(self, command: ClaimLibraryCommand) -> None:
        """Make the account the library's creator; grants left on the same ID are dropped.

        Args:
            command: The account and the library.
        """
        library = command.library.casefold()
        await self.grants.claim(library, AccountId(command.account_id))
        creator = LibraryGrant(
            library=library,
            kind=SubjectKind.USER,
            subject=command.account_id,
            role=LibraryRole.CREATOR,
        )
        await self.log.record(
            _access_event(
                self.clock, library, command.account_id, AccessChange.LIBRARY_CREATED, creator
            )
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class DropLibraryGrantsUseCase:
    """Implements ``ports.driving.DropLibraryGrants``."""

    grants: LibraryGrantRepository
    """Who holds which role on which library."""
    log: AccessLog
    """The access log."""
    clock: Clock
    """The current time."""

    async def __call__(self, command: DropLibraryGrantsCommand) -> None:
        """Drop every grant on the library and log its deletion.

        A removed private library stays marked private (it fails closed until ingestion adds a
        library of that ID again and says what it is).

        Args:
            command: The library and who removed it.
        """
        library = command.library.casefold()
        await self.grants.clear(library)
        await self.log.record(
            _access_event(self.clock, library, command.actor_id, AccessChange.LIBRARY_DELETED)
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class MarkLibraryPrivateUseCase:
    """Implements ``ports.driving.MarkLibraryPrivate``."""

    private: PrivateLibraries | None = None
    """Which libraries are private; ``None`` notes nothing (and then no library is reached by
    a rule for every library)."""

    async def __call__(self, command: MarkLibraryPrivateCommand) -> None:
        """Note whether the library is private.

        Args:
            command: The library and whether it is private.
        """
        if self.private is not None:
            await self.private.set_private(command.library.casefold(), private=command.private)
