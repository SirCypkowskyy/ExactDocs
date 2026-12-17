"""Role rules: what they match about an account, what they give, and the library roles."""

import re
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

from exactdocs.identity.constants import (
    DEFAULT_LIBRARY_ROLE_RULE,
    GITHUB_ORG_PATTERN,
    GITHUB_TEAM_PATTERN,
)
from exactdocs.identity.errors import InvalidRoleRuleError
from exactdocs.identity.models._accounts import AccountId
from exactdocs_kernel import LIBRARY_ID_PATTERN


class LibraryRole(StrEnum):
    """What an account may do with one library (``viewer < contributor < admin < creator``).

    ``viewer`` searches and reads. ``contributor`` also imports content (versions, syncs, tags).
    ``admin`` also configures the library (paths, tag rules, chunking, retrieval, schedule) and
    removes versions. ``creator`` also removes the library and grants the ``admin`` role. An
    account's effective role on a library is the highest one it is granted, directly or through
    a group.
    """

    VIEWER = "viewer"
    CONTRIBUTOR = "contributor"
    ADMIN = "admin"
    CREATOR = "creator"

    @property
    def rank(self) -> int:
        """Order the roles: a higher rank may do everything a lower one may.

        Returns:
            0 for ``viewer`` up to 3 for ``creator``.
        """
        return list(LibraryRole).index(self)

    def allows(self, needed: LibraryRole) -> bool:
        """Tell whether this role may do what ``needed`` allows.

        Args:
            needed: The lowest role that may do it.

        Returns:
            ``True`` when this role is ``needed`` or higher.
        """
        return self.rank >= needed.rank


@dataclass(frozen=True, slots=True, kw_only=True)
class LibraryCreationPolicy:
    """An operator's instance-wide creation allowlist; empty permits operators only."""

    users: frozenset[str] = frozenset()
    """Exact stable account IDs, including verified unlinked provider:subject IDs."""
    groups: frozenset[str] = frozenset()
    """Exact mapped group names, including any provider prefix."""

    @property
    def role_rules(self) -> tuple[RoleRule, ...]:
        """``groups`` as read-only rules of any provider.

        Returns:
            One ``create_libraries`` rule per group.
        """
        return tuple(
            RoleRule(
                id=f"config:library_creation:{group}",
                provider=None,
                source=RuleSource.GROUP,
                value=group,
                grant=RuleGrant.CREATE_LIBRARIES,
                configured=True,
            )
            for group in sorted(self.groups)
        )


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


class RuleGrant(StrEnum):
    """What a role rule gives: an instance role, or a role on libraries."""

    INSTANCE_ADMIN = "instance_admin"
    """The account role ``admin``: an operator."""
    CREATE_LIBRARIES = "create_libraries"
    """May create libraries where ``[library_creation]`` restricts it."""
    VIEWER = "viewer"
    CONTRIBUTOR = "contributor"
    ADMIN = "admin"

    @property
    def library_role(self) -> LibraryRole | None:
        """The library role this grant gives.

        Returns:
            The role, or ``None`` for an instance grant.
        """
        if self in {RuleGrant.INSTANCE_ADMIN, RuleGrant.CREATE_LIBRARIES}:
            return None
        return LibraryRole(self.value)


@dataclass(frozen=True, slots=True, kw_only=True)
class Memberships:
    """What role rules can match about one account: its origin provider, groups and roles."""

    provider: str | None
    """The provider the account was created through; ``None`` for a local account."""
    groups: frozenset[str] = frozenset()
    """Its groups, as ExactDocs stores them (``group_prefix`` included)."""
    roles: frozenset[str] = frozenset()
    """Its role claim values, as the provider sends them."""


@dataclass(frozen=True, slots=True, kw_only=True)
class RoleRule:
    """Who gets what from their memberships at a sign-in provider (#577).

    A rule pairs a source (a GitHub organization or team, a group, a role value) with a grant
    (instance admin, may create libraries, or a library role on every library or on some). It
    only ever adds: an account's access is the highest of its own and its rules'. "Every
    library" leaves out private libraries, which a rule reaches only by naming them.
    """

    id: str
    """Unique; ``config:...`` for a rule of the configuration file."""
    provider: str | None
    """The sign-in provider whose accounts it matches; ``None`` for any (only
    ``[library_creation].groups``, whose names carry their prefix already)."""
    source: RuleSource
    """What kind of membership it matches."""
    value: str
    """The organization, ``org/team``, group or role value, as the provider names it."""
    grant: RuleGrant
    """What it gives."""
    libraries: frozenset[str] | None = None
    """The libraries a library role is given on (lower-case IDs); ``None`` for every library
    that is not private. Always ``None`` for an instance grant."""
    configured: bool = False
    """Set by the configuration file, so read-only."""
    created_by: AccountId | None = None
    """Who added a stored rule."""
    created_at: datetime | None = None
    """When a stored rule was added."""

    def __post_init__(self) -> None:
        """Check the value's form and that only a library role names libraries.

        Raises:
            InvalidRoleRuleError: The value is blank or not a GitHub name where one is needed,
                libraries are named for an instance grant or are not library IDs, or a rule of
                any provider is not a group rule.
        """
        if problem := self._problem():
            raise InvalidRoleRuleError(problem)

    def _problem(self) -> str | None:
        """Say what makes the rule unusable.

        Returns:
            The reason, or ``None`` for a usable rule.
        """
        patterns = {
            RuleSource.GITHUB_ORG: (
                GITHUB_ORG_PATTERN,
                "a GitHub organization is a name like acme",
            ),
            RuleSource.GITHUB_TEAM: (GITHUB_TEAM_PATTERN, "a GitHub team is org/team-slug"),
        }
        # The configuration file's group names (admin_groups) are taken as they are written.
        if not self.configured and (not self.value or self.value != self.value.strip()):
            return "the source must not be blank or padded"
        if scope := self._scope_problem():
            return scope
        if self.source in patterns and not re.fullmatch(patterns[self.source][0], self.value):
            return patterns[self.source][1]
        if self.libraries is not None and self.grant.library_role is None:
            return "only a library role is given on chosen libraries"
        if self.libraries is not None and (
            not self.libraries
            or any(
                library != library.casefold() or not re.fullmatch(LIBRARY_ID_PATTERN, library)
                for library in self.libraries
            )
        ):
            return "libraries must be lower-case /owner/repo IDs"
        return None

    def _scope_problem(self) -> str | None:
        """Say what is wrong with whom the rule matches: any provider, or every account.

        Returns:
            The reason, or ``None``.
        """
        if self.source is RuleSource.EVERYONE:
            # The default role only reads, and never reaches a private library.
            usable = (
                self.configured
                and self.provider is None
                and self.grant is RuleGrant.VIEWER
                and self.libraries is None
            )
            return None if usable else "only [auth].default_library_role matches every account"
        if self.provider is None and not (
            self.configured
            and self.source is RuleSource.GROUP
            and self.grant is RuleGrant.CREATE_LIBRARIES
        ):
            return "only [auth.library_creation].groups apply to every provider"
        return None


def default_library_role_rule(role: LibraryRole) -> RoleRule:
    """Return ``[auth].default_library_role`` as a read-only rule matching every account.

    Args:
        role: The default role; only ``viewer`` makes a usable rule.

    Returns:
        The rule, for every library that is not private; building it refuses any other role
        (``InvalidRoleRuleError``).
    """
    return RoleRule(
        id=DEFAULT_LIBRARY_ROLE_RULE,
        provider=None,
        source=RuleSource.EVERYONE,
        value="",
        grant=RuleGrant(role.value),
        configured=True,
    )


def github_rule_targets(
    rules: Iterable[RoleRule], provider: str
) -> tuple[frozenset[str], frozenset[str]]:
    """Return the GitHub organizations and teams the rules of a provider name.

    Args:
        rules: The rules in force.
        provider: The GitHub provider's name.

    Returns:
        The organizations and the ``org/team`` names, case folded.
    """
    mine = [rule for rule in rules if rule.provider == provider]
    return (
        frozenset(r.value.casefold() for r in mine if r.source is RuleSource.GITHUB_ORG),
        frozenset(r.value.casefold() for r in mine if r.source is RuleSource.GITHUB_TEAM),
    )
