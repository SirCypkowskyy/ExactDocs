"""Role rules, and the role and groups of an account."""

from typing import Protocol

from exactdocs.identity.dtos import (
    AccountMemberships,
    AddRoleRuleCommand,
    ListRoleRulesQuery,
    MembershipsQuery,
    RemoveRoleRuleCommand,
    RoleRuleList,
    RoleRuleSummary,
)


class ListRoleRules(Protocol):
    """List every role rule and the providers rules can name (operators only)."""

    async def __call__(self, query: ListRoleRulesQuery) -> RoleRuleList:
        """Run the use case.

        Args:
            query: Who asks.

        Returns:
            The rules and the providers.
        """
        ...


class AddRoleRule(Protocol):
    """Add a role rule (operators only); its access applies at once."""

    async def __call__(self, command: AddRoleRuleCommand) -> RoleRuleSummary:
        """Run the use case.

        Args:
            command: Who adds it, and the rule.

        Returns:
            The rule stored.
        """
        ...


class RemoveRoleRule(Protocol):
    """Remove a stored role rule (operators only); its access ends at once."""

    async def __call__(self, command: RemoveRoleRuleCommand) -> None:
        """Run the use case.

        Args:
            command: Who removes it, and which.
        """
        ...


class GetMemberships(Protocol):
    """Tell an account's role and groups, for rules another domain keeps about them (#731)."""

    async def __call__(self, query: MembershipsQuery) -> AccountMemberships | None:
        """Resolve them from current authenticated identity state.

        Args:
            query: The caller and optional verified OAuth identity.

        Returns:
            The role and the groups; ``None`` for a disabled or unknown account.
        """
        ...
