"""Store the mode rule of a role or a group."""

from dataclasses import dataclass

from exactdocs.retrieval.dtos import ModeRuleOut, SaveModeRuleCommand
from exactdocs.retrieval.models import ModeRule
from exactdocs.retrieval.use_cases._modes._administration._rules._configured import (
    refuse_configured,
)
from exactdocs.retrieval.use_cases._modes._policy import ModePolicy


@dataclass(frozen=True, slots=True, kw_only=True)
class SaveModeRuleUseCase:
    """Implements ``ports.driving.SaveModeRule``."""

    policy: ModePolicy
    """The mode rules."""

    async def __call__(self, command: SaveModeRuleCommand) -> ModeRuleOut:
        """Store the rule of a role or a group, replacing the one it had.

        Args:
            command: The role or group, and its modes.

        Returns:
            The rule stored (``InvalidModeRuleError`` from ``ModeRule`` for a role that is not
            an account role, ``ConfiguredModeRuleError`` for a rule of the configuration file).
        """
        rule = ModeRule(kind=command.kind, subject=command.subject, modes=frozenset(command.modes))
        refuse_configured(self.policy, rule.kind, rule.subject)
        await self.policy.settings.save_rule(rule)
        return ModeRuleOut.from_model(rule)
