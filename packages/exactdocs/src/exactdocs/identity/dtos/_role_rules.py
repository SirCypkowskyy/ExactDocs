"""Role rules: which provider groups and roles get which library roles."""

from datetime import datetime
from typing import Literal, Self

from pydantic import (
    Field,
)

from exactdocs.identity.dtos._base import Dto, SortedLibraryIds
from exactdocs.identity.models import (
    RoleRule,
)
from exactdocs_kernel import (
    MAX_NAME,
)

_RuleSource = Literal["github_org", "github_team", "group", "role"]
_ShownRuleSource = Literal["github_org", "github_team", "group", "role", "everyone"]
_RuleGrant = Literal["instance_admin", "create_libraries", "viewer", "contributor", "admin"]


class RoleRuleSummary(Dto):
    """A role rule (#577): who it matches at a provider, and what it gives them."""

    id: str
    """The rule's ID; `config:...` for a rule of the configuration file."""
    provider: str | None
    """The sign-in provider whose accounts it matches; null for any (only
    `[auth.library_creation].groups`, whose names carry their provider's prefix)."""
    source: _ShownRuleSource
    """`github_org`, `github_team`, `group`, `role` (a value of the provider's `role_claim`), or
    `everyone` (`[auth].default_library_role`: every account, with an empty `value`)."""
    value: str
    """The organization, `org/team`, group or role value, as the provider names it."""
    grant: _RuleGrant
    """`instance_admin`, `create_libraries`, or the library role it gives."""
    libraries: list[str] | None
    """The libraries a library role is given on; null for every library that is not private."""
    configured: bool
    """Set by the configuration file: read-only here."""
    created_by: str | None = None
    """The username of who added it; null for a configured rule (or an account that is gone)."""
    created_at: datetime | None = None
    """When it was added; null for a configured rule."""

    @classmethod
    def from_model(cls, rule: RoleRule, *, created_by: str | None = None) -> Self:
        """Map a rule to its boundary representation.

        Args:
            rule: The rule.
            created_by: Who added it, by username.

        Returns:
            Its summary.
        """
        return cls(
            id=rule.id,
            provider=rule.provider,
            source=rule.source.value,
            value=rule.value,
            grant=rule.grant.value,
            libraries=None if rule.libraries is None else sorted(rule.libraries),
            configured=rule.configured,
            created_by=created_by,
            created_at=rule.created_at,
        )


class RuleProviderSummary(Dto):
    """A sign-in provider as role rules see it."""

    name: str
    """The provider's name, as rules name it."""
    display_name: str
    """What its sign-in button says."""
    github: bool
    """Whether it is GitHub: its rules may name organizations and teams."""
    role_claim: bool
    """Whether it reads a role claim: its rules may name role values."""
    configured_rules_only: bool
    """Only the configuration file's rules apply to it: adding one here is refused."""


class RoleRuleList(Dto):
    """Every role rule, the configuration file's first, and the providers they can name."""

    rules: list[RoleRuleSummary]
    """The rules: configured ones first, then the stored ones, oldest first."""
    providers: list[RuleProviderSummary]
    """The configured sign-in providers, by name."""


class ListRoleRulesQuery(Dto):
    """Ask for every role rule (operators only)."""

    caller_id: str
    """Who asks."""


class RoleRuleRequest(Dto):
    """A role rule to add: a provider's membership and what it gives."""

    provider: str = Field(min_length=1, max_length=MAX_NAME)
    """The sign-in provider whose accounts it matches."""
    source: _RuleSource
    """`github_org` and `github_team` for a GitHub provider; `role` for one with a
    `role_claim`; `group` for any."""
    value: str = Field(min_length=1, max_length=MAX_NAME)
    """The organization (`acme`), team (`acme/docs-writers`), group or role value, as the provider
    names it (a group without `group_prefix`)."""
    grant: _RuleGrant
    """`instance_admin`, `create_libraries`, or a library role: `viewer`, `contributor`,
    `admin`."""
    libraries: SortedLibraryIds | None = None
    """For a library role: the libraries it is given on (`/owner/repo`); null for every library
    that is not private (present and future)."""


class AddRoleRuleCommand(RoleRuleRequest):
    """Add a role rule (operators only)."""

    caller_id: str
    """Who adds it."""


class RemoveRoleRuleCommand(Dto):
    """Remove a stored role rule (operators only)."""

    caller_id: str
    """Who removes it."""
    rule_id: str
    """The rule's ID."""
