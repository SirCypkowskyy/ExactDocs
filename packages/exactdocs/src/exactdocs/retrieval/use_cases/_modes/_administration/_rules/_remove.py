"""Remove the stored mode rule of a role or a group."""

from dataclasses import dataclass

from exactdocs.retrieval.dtos import RemoveModeRuleCommand
from exactdocs.retrieval.errors import UnknownModeRuleError
from exactdocs.retrieval.use_cases._modes._administration._rules._configured import (
    refuse_configured,
)
from exactdocs.retrieval.use_cases._modes._policy import ModePolicy


@dataclass(frozen=True, slots=True, kw_only=True)
class RemoveModeRuleUseCase:
    """Implements ``ports.driving.RemoveModeRule``."""

    policy: ModePolicy
    """The mode rules."""

    async def __call__(self, command: RemoveModeRuleCommand) -> None:
        """Remove the stored rule of a role or a group.

        Args:
            command: The role or the group.

        Raises:
            UnknownModeRuleError: No rule is stored for it (``ConfiguredModeRuleError`` when the
                configuration file sets it).
        """
        refuse_configured(self.policy, command.kind, command.subject)
        if not await self.policy.settings.remove_rule(command.kind, command.subject):
            raise UnknownModeRuleError(command.kind.value, command.subject)
