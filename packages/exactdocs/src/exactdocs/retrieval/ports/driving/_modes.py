"""Which retrieval mode a library, an account, a role or a group may use, and which one it does."""

from typing import Protocol

from exactdocs.retrieval.dtos import (
    AccountRetrievalOut,
    ForgetLibraryCommand,
    GetAccountRetrievalQuery,
    GetLibraryRetrievalQuery,
    LibraryRetrievalOut,
    ListModeRulesQuery,
    ModeRuleOut,
    ModeRulesOut,
    RemoveModeRuleCommand,
    SaveModeRuleCommand,
    SetAccountRetrievalCommand,
    SetLibraryRetrievalCommand,
)


class GetLibraryRetrieval(Protocol):
    """Read a library's retrieval mode and the mode its searches use now.

    Raises ``UnknownLibraryError`` when there is no such library.
    """

    async def __call__(self, query: GetLibraryRetrievalQuery) -> LibraryRetrievalOut:
        """Run the use case.

        Args:
            query: The library.

        Returns:
            Its setting, the mode its searches use now, and the modes available.
        """
        ...


class SetLibraryRetrieval(Protocol):
    """Set or clear a library's retrieval mode; it must be a mode that can run now.

    Raises ``UnknownLibraryError`` when there is no such library, ``UnavailableModeError`` when
    the mode is unknown or a model role it needs is not configured.
    """

    async def __call__(self, command: SetLibraryRetrievalCommand) -> LibraryRetrievalOut:
        """Run the use case.

        Args:
            command: The library and its mode (none: clear it).

        Returns:
            The stored setting, the mode its searches use now, and the modes available.
        """
        ...


class ForgetLibrary(Protocol):
    """Drop what retrieval keeps for a removed library (its mode); a no-op for an unknown one."""

    async def __call__(self, command: ForgetLibraryCommand) -> None:
        """Run the use case.

        Args:
            command: The removed library.
        """
        ...


class GetAccountRetrieval(Protocol):
    """Read the default mode an account chose for its own searches, and the modes it may use."""

    async def __call__(self, query: GetAccountRetrievalQuery) -> AccountRetrievalOut:
        """Run the use case.

        Args:
            query: The account: the caller's.

        Returns:
            Its own mode, the mode its searches use now, and each mode's state.
        """
        ...


class SetAccountRetrieval(Protocol):
    """Set or clear an account's own default mode (#731).

    Raises ``UnavailableModeError`` when the mode is unknown or cannot run now and
    ``ModeNotAllowedError`` when the account may not use it.
    """

    async def __call__(self, command: SetAccountRetrievalCommand) -> AccountRetrievalOut:
        """Run the use case.

        Args:
            command: The account and its mode, or none to clear it.

        Returns:
            Its own mode, the mode its searches use now, and each mode's state.
        """
        ...


class ListModeRules(Protocol):
    """List the mode rules: which modes each role's accounts and each group's members may use."""

    async def __call__(self, query: ListModeRulesQuery) -> ModeRulesOut:
        """Run the use case.

        Args:
            query: Nothing to choose.

        Returns:
            The rules, configured ones first, and each mode's state.
        """
        ...


class SaveModeRule(Protocol):
    """Set the modes a role or a group may use, replacing its stored rule.

    Raises ``InvalidModeRuleError`` for a role that is not an account role and
    ``ConfiguredModeRuleError`` when the configuration file sets that role's or group's rule.
    """

    async def __call__(self, command: SaveModeRuleCommand) -> ModeRuleOut:
        """Run the use case.

        Args:
            command: The role or group, and its modes.

        Returns:
            The rule stored.
        """
        ...


class RemoveModeRule(Protocol):
    """Remove the stored mode rule of a role or a group.

    Raises ``UnknownModeRuleError`` when none is stored and ``ConfiguredModeRuleError`` when the
    configuration file sets it.
    """

    async def __call__(self, command: RemoveModeRuleCommand) -> None:
        """Run the use case.

        Args:
            command: The role or the group.
        """
        ...
