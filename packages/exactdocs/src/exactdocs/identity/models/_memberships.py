"""What a role rule can match about an account: the kind of source, and its memberships."""

from dataclasses import dataclass
from enum import StrEnum


class RuleSource(StrEnum):
    """What a role rule matches: a GitHub organization or team, a group, a role value, or anyone."""

    EVERYONE = "everyone"
    """Every account, local or of any provider: only ``[auth].default_library_role``."""

    GITHUB_ORG = "github_org"
    """Active members of a GitHub organization (group ``github:<org>``)."""
    GITHUB_TEAM = "github_team"
    """Active members of a GitHub team, ``org/team-slug`` (group ``github:<org>/<team>``)."""
    GROUP = "group"
    """Members of a group of the provider's groups claim, as the provider names it."""
    ROLE = "role"
    """Holders of a value of the provider's role claim."""


@dataclass(frozen=True, slots=True, kw_only=True)
class Memberships:
    """What role rules can match about one account: its origin provider, groups and roles."""

    provider: str | None
    """The provider the account was created through; ``None`` for a local account."""
    groups: frozenset[str] = frozenset()
    """Its groups, as ExactDocs stores them (``group_prefix`` included)."""
    roles: frozenset[str] = frozenset()
    """Its role claim values, as the provider sends them."""
