"""List the mode rules in force and each mode's state."""

from dataclasses import dataclass

from exactdocs.retrieval.dtos import ListModeRulesQuery, ModeRuleOut, ModeRulesOut, ModeStatusOut
from exactdocs.retrieval.use_cases._modes._retrieval import RetrievalModes


@dataclass(frozen=True, slots=True, kw_only=True)
class ListModeRulesUseCase:
    """Implements ``ports.driving.ListModeRules``."""

    modes: RetrievalModes
    """The instance's modes and the mode policy."""

    async def __call__(self, query: ListModeRulesQuery) -> ModeRulesOut:
        """List the rules in force and each mode's state for the instance's own roles.

        Args:
            query: Nothing to choose.

        Returns:
            The rules, configured ones first, and the modes.
        """
        del query
        return ModeRulesOut(
            rules=[ModeRuleOut.from_model(rule) for rule in await self.modes.policy.rules()],
            instance_mode=self.modes.instance_mode,
            # Not limited to the operator's own account: a rule is written for other accounts.
            modes=ModeStatusOut.all_of(await self.modes.registry(None)),
        )
