"""The instance's and accounts' retrieval mode settings and the mode rules, in dicts."""

from dataclasses import dataclass, field

from exactdocs.retrieval.kinds import ModeRuleKind
from exactdocs.retrieval.models import ModeRule, RetrievalMode


@dataclass(frozen=True, slots=True, kw_only=True)
class InMemoryModeSettings:
    """Implements ``ports.driven.ModeSettings`` in dicts."""

    stored: dict[tuple[ModeRuleKind, str], ModeRule] = field(default_factory=dict)
    """Rule by kind and subject."""
    accounts: dict[str, RetrievalMode] = field(default_factory=dict)
    """Own default mode by account ID."""

    async def rules(self) -> list[ModeRule]:
        """Read every stored rule.

        Returns:
            The rules, roles before groups, each kind sorted by subject.
        """
        return sorted(
            self.stored.values(), key=lambda rule: (rule.kind is ModeRuleKind.GROUP, rule.subject)
        )

    async def save_rule(self, rule: ModeRule) -> None:
        """Replace the rule of the role or group.

        Args:
            rule: The rule.
        """
        self.stored[rule.kind, rule.subject] = rule

    async def remove_rule(self, kind: ModeRuleKind, subject: str) -> bool:
        """Delete the rule of a role or a group.

        Args:
            kind: ``role`` or ``group``.
            subject: The role or the group.

        Returns:
            Whether there was one.
        """
        return self.stored.pop((kind, subject), None) is not None

    async def account_mode(self, account: str) -> RetrievalMode | None:
        """Read an account's own default mode.

        Args:
            account: The account's ID.

        Returns:
            The mode, or ``None``.
        """
        return self.accounts.get(account)

    async def set_account_mode(self, account: str, mode: RetrievalMode | None) -> None:
        """Store an account's own default mode, or clear it.

        Args:
            account: The account's ID.
            mode: The mode, or ``None``.
        """
        if mode is None:
            self.accounts.pop(account, None)
        else:
            self.accounts[account] = mode
