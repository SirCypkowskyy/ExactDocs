"""What an operator sees and sets: AI provider profiles, model roles and what AI calls spent."""

from typing import Protocol

from exactdocs.retrieval.dtos import (
    AiUsageOut,
    CheckProviderCommand,
    ModelChecksOut,
    ProviderListOut,
    ProviderNameQuery,
    ProviderOut,
    RoleListOut,
    RoleOut,
    SaveProviderCommand,
    SetRoleThinkingCommand,
    SpendHistoryOut,
    SpendHistoryQuery,
)


class ListProviders(Protocol):
    """List every AI provider profile: configured ones (read-only) and stored ones."""

    async def __call__(self) -> ProviderListOut:
        """Run the use case.

        Returns:
            The profiles, without keys or header values.
        """
        ...


class GetProvider(Protocol):
    """Read one AI provider profile. Raises ``UnknownProviderError``."""

    async def __call__(self, query: ProviderNameQuery) -> ProviderOut:
        """Run the use case.

        Args:
            query: The profile's name.

        Returns:
            The profile, without its key or header values.
        """
        ...


class SaveProvider(Protocol):
    """Create or replace a profile over the REST API; its key is sealed, never returned.

    Raises ``InvalidProviderError``, ``ProviderExistsError`` (create), ``ProviderReadOnlyError``
    (a configured name), ``ProviderUnsupportedError`` and ``SecretKeyRequiredError``.
    """

    async def __call__(self, command: SaveProviderCommand) -> ProviderOut:
        """Run the use case.

        Args:
            command: The profile.

        Returns:
            The stored profile, without its key.
        """
        ...


class DeleteProvider(Protocol):
    """Delete a stored profile.

    Raises ``UnknownProviderError``, ``ProviderReadOnlyError`` and ``ProviderInUseError`` (an
    instance role uses it).
    """

    async def __call__(self, command: ProviderNameQuery) -> None:
        """Run the use case.

        Args:
            command: The profile's name.
        """
        ...


class CheckProvider(Protocol):
    """Make one minimal call per role that uses a profile (or to a model named).

    Raises ``UnknownProviderError`` and ``NothingToCheckError``.
    """

    async def __call__(self, command: CheckProviderCommand) -> ModelChecksOut:
        """Run the use case.

        Args:
            command: The profile, and optionally a role and a model.

        Returns:
            One check per call.
        """
        ...


class CheckRoles(Protocol):
    """Make one minimal call per configured instance role (``exactdocs ai check``)."""

    async def __call__(self) -> ModelChecksOut:
        """Run the use case.

        Returns:
            One check per role that is set; none when no role is.
        """
        ...


class ListRoles(Protocol):
    """Show the instance's roles and the model each uses."""

    async def __call__(self) -> RoleListOut:
        """Run the use case.

        Returns:
            One entry per role.
        """
        ...


class SetRoleThinking(Protocol):
    """Set or clear an instance role's thinking level over the REST API (#421).

    Raises ``RoleTakesNoThinkingError`` (not ``llm`` or ``judge``), ``RoleConfiguredError``
    (the level is set in the environment or the configuration file) and
    ``ThinkingUnsupportedError`` (the role's model cannot take a level).
    """

    async def __call__(self, command: SetRoleThinkingCommand) -> RoleOut:
        """Run the use case.

        Args:
            command: The role and its level.

        Returns:
            The role as it is now.
        """
        ...


class GetAiUsage(Protocol):
    """Show what AI calls spent per scope today and this month, and the budgets left (admins)."""

    async def __call__(self) -> AiUsageOut:
        """Run the use case.

        Returns:
            The instance, the embedding budget, then every library and user that spent this month.
        """
        ...


class GetSpendHistory(Protocol):
    """Show what one scope spent per UTC day or month over a bounded range (admins).

    Raises ``InvalidSpendHistoryError`` when the scope ID does not fit the kind, or the range
    ends before it starts or holds more than ``SpendWindow.history_limit`` windows.
    """

    async def __call__(self, query: SpendHistoryQuery) -> SpendHistoryOut:
        """Run the use case.

        Args:
            query: The scope, the window and the range.

        Returns:
            One entry per window of the range, oldest first, zero where nothing was spent.
        """
        ...
