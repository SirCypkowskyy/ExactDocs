"""Mode settings that store nothing, for processes without stored rules."""

from collections.abc import Sequence
from dataclasses import dataclass

from exactdocs.retrieval.kinds import ModeRuleKind
from exactdocs.retrieval.models import ModeRule, RetrievalMode


@dataclass(frozen=True, slots=True, kw_only=True)
class NoModeSettings:
    """Implements ``ports.driven.ModeSettings`` for a process that stores none (tests, evals)."""

    async def rules(self) -> Sequence[ModeRule]:
        """Read nothing.

        Returns:
            No rule.
        """
        return ()

    async def save_rule(self, rule: ModeRule) -> None:
        """Store nothing.

        Args:
            rule: The rule.
        """
        del rule

    async def remove_rule(self, kind: ModeRuleKind, subject: str) -> bool:
        """Delete nothing.

        Args:
            kind: ``role`` or ``group``.
            subject: The role or the group.

        Returns:
            False.
        """
        del kind, subject
        return False

    async def account_mode(self, account: str) -> RetrievalMode | None:
        """Find nothing.

        Args:
            account: The account's ID.

        Returns:
            ``None``.
        """
        del account
        return None

    async def set_account_mode(self, account: str, mode: RetrievalMode | None) -> None:
        """Store nothing.

        Args:
            account: The account's ID.
            mode: The mode.
        """
        del account, mode
