"""The role rules admins added, and the roles an edit changes."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass

from exactdocs.identity.adapters.driven.memory._accounts._users import InMemoryAccountRepository
from exactdocs.identity.adapters.driven.memory._role_edits import apply_roles, current_accounts
from exactdocs.identity.models import AccountId, Memberships, RoleRule, RoleSnapshot
from exactdocs.identity.ports.driven import RecomputeRoles


@dataclass(frozen=True, slots=True, kw_only=True)
class InMemoryRoleRuleRepository:
    """Implements ``ports.driven.RoleRuleRepository``. For tests."""

    accounts: InMemoryAccountRepository
    """Account store shared with the identity links."""
    memberships: Callable[[], Mapping[AccountId, Memberships]]
    """Current origin memberships."""
    rules: dict[str, RoleRule]
    """Stored rules in insertion order."""

    async def stored(self) -> list[RoleRule]:
        """Return every stored rule, oldest first.

        Returns:
            The rules.
        """
        return list(self.rules.values())

    async def add(self, rule: RoleRule, *, recompute: RecomputeRoles | None) -> bool:
        """Store a rule unless its provider has the same source and grant stored.

        Args:
            rule: The rule.
            recompute: Decide account roles in this write turn, or ``None`` for a library rule.

        Returns:
            Whether it was stored.
        """
        if any(_same_rule(rule, other) for other in self.rules.values()):
            return False
        proposed = {**self.rules, rule.id: rule}
        self._publish_rule_edit(proposed, recompute)
        return True

    async def remove(self, rule_id: str, *, recompute: RecomputeRoles | None) -> RoleRule | None:
        """Remove a rule.

        Args:
            rule_id: Its ID.
            recompute: Decide account roles in this write turn, or ``None`` for a library rule.

        Returns:
            The rule removed, or ``None``.
        """
        proposed = self.rules.copy()
        removed = proposed.pop(rule_id, None)
        if removed is not None:
            self._publish_rule_edit(proposed, recompute)
        return removed

    def _publish_rule_edit(
        self, proposed: dict[str, RoleRule], recompute: RecomputeRoles | None
    ) -> None:
        """Stage every replacement before publishing either map, without yielding.

        Args:
            proposed: The next stored rules.
            recompute: The decision for an instance rule.
        """
        if recompute is not None:
            snapshot = RoleSnapshot(
                stored=tuple(proposed.values()),
                accounts=current_accounts(self.accounts),
                memberships=self.memberships(),
            )
            roles = recompute(snapshot)
            apply_roles(
                self.accounts,
                {key: value for key, value in roles.items() if key in snapshot.memberships},
            )
        self.rules.clear()
        self.rules.update(proposed)


def _same_rule(one: RoleRule, other: RoleRule) -> bool:
    """Tell whether two rules match the same people and give the same thing.

    Args:
        one: A rule.
        other: Another rule.

    Returns:
        Whether their provider, source, value, grant and libraries are equal.
    """
    return (one.provider, one.source, one.value, one.grant, one.libraries) == (
        other.provider,
        other.source,
        other.value,
        other.grant,
        other.libraries,
    )
