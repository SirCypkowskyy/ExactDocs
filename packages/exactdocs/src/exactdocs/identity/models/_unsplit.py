"""Identity entities and value objects not yet split into topic modules. Pure Python, no I/O.

What is left are library roles, role rules and the sign-in provider policies they match (#948).
``SignInPolicy`` and ``RoleRule`` import each other, and ``build_identity`` names both
``LibraryRole`` and ``LibraryCreationPolicy``, so one more module would raise its origins.
"""

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum

from exactdocs.identity.constants import (
    GITHUB_ORG_PATTERN,
    GITHUB_TEAM_PATTERN,
    PROVIDER_NAME_PATTERN,
)
from exactdocs.identity.errors import InvalidRoleRuleError
from exactdocs.identity.models._accounts import AccountId, Role
from exactdocs.identity.models._icons import BuiltInIcon, ProviderIcon
from exactdocs.identity.models._memberships import Memberships, RuleSource
from exactdocs_kernel import LIBRARY_ID_PATTERN


@dataclass(frozen=True, slots=True, kw_only=True)
class SignInPolicy:
    """Who a sign-in provider admits, with which role and groups, and for how long.

    ``allowed_groups`` and ``admin_groups`` name groups as the identity provider sends them;
    ``group_prefix`` only changes the name ExactDocs stores. Only ``allowed_groups`` (or
    ``allow_any_user``) admits anyone: an admin group decides the role of who is admitted.
    With ``auto_create_users`` off, only identities linked to an account already sign in (people
    link them from Account settings); nobody gets a new account through the provider.
    """

    name: str
    """The provider's name (``[a-z0-9-]``): in URLs and in the ``<username>@<name>`` fallback."""
    display_name: str
    """What the sign-in button says."""
    allowed_groups: frozenset[str] = frozenset()
    """Groups whose members may sign in."""
    allow_any_user: bool = False
    """Admit everyone the provider vouches for; required when ``allowed_groups`` is empty."""
    admin_groups: frozenset[str] = frozenset()
    """Groups whose members are ``admin`` (else ``user``), at every sign-in and revalidation."""
    group_prefix: str = ""
    """Put before each stored group name (``corp:`` stores ``payments`` as ``corp:payments``)."""
    revalidate_every: timedelta
    """How often memberships are checked again with the stored refresh token."""
    grace: timedelta
    """How long access lasts without a successful check: the provider unreachable, or no
    refresh token at all."""
    auto_create_users: bool = True
    """Create the account of an identity's first sign-in; when off, only linked identities sign
    in."""
    icon: BuiltInIcon | None = None
    """The built-in icon its buttons show; ``None`` for none (or for ``icon_file``)."""
    icon_file: ProviderIcon | None = None
    """The operator's own icon, served by ExactDocs; not together with ``icon``."""
    github: bool = False
    """Whether the provider is GitHub, whose organizations and teams rules may name."""
    reads_roles: bool = False
    """Whether the provider reads a role claim, whose values rules may name."""
    rules: tuple[RoleRule, ...] = ()
    """The role rules the configuration file sets for this provider (``admin_groups`` apart)."""
    configured_rules_only: bool = False
    """Only the configuration file's rules apply to this provider; stored ones are ignored."""

    def __post_init__(self) -> None:
        """Check the name, that the policy admits someone on purpose, and its one icon.

        Raises:
            ValueError: The name is not ``[a-z0-9-]``, nobody is admitted without
                ``allow_any_user``, a duration is not positive, or both icons are set.
        """
        if self.icon is not None and self.icon_file is not None:
            message = f"sign-in provider {self.name!r}: set icon or icon_file, not both"
            raise ValueError(message)
        if not re.fullmatch(PROVIDER_NAME_PATTERN, self.name):
            message = f"sign-in provider name {self.name!r} must match {PROVIDER_NAME_PATTERN}"
            raise ValueError(message)
        if not self.allowed_groups and not self.allow_any_user:
            message = f"sign-in provider {self.name!r}: set allowed_groups or allow_any_user"
            raise ValueError(message)
        if self.revalidate_every <= timedelta(0) or self.grace <= timedelta(0):
            message = f"sign-in provider {self.name!r}: revalidation times must be positive"
            raise ValueError(message)

    def admits(self, groups: Iterable[str]) -> bool:
        """Whether someone in ``groups`` may sign in.

        Args:
            groups: The person's groups, as the provider names them.

        Returns:
            ``True`` with ``allow_any_user``, or when one of the groups is allowed.
        """
        return self.allow_any_user or bool(self.allowed_groups.intersection(groups))

    def role_for(self, groups: Iterable[str]) -> Role:
        """Return the role of someone in ``groups``.

        Args:
            groups: The person's groups, as the provider names them.

        Returns:
            ``admin`` while one of them is an admin group, else ``user``.
        """
        return Role.ADMIN if self.admin_groups.intersection(groups) else Role.USER

    def stored_groups(self, groups: Iterable[str]) -> frozenset[str]:
        """Return the ExactDocs group names of ``groups`` (``group_prefix`` put before each).

        Args:
            groups: The person's groups, as the provider names them.

        Returns:
            The names to store.
        """
        return frozenset(f"{self.group_prefix}{group}" for group in groups)

    @property
    def configured_role_rules(self) -> tuple[RoleRule, ...]:
        """The configuration file's rules: ``admin_groups`` first, then ``rules``.

        Returns:
            The rules, read-only (``configured``).
        """
        admins = tuple(
            RoleRule(
                id=f"config:{self.name}:admin_groups:{group}",
                provider=self.name,
                source=RuleSource.GROUP,
                value=group,
                grant=RuleGrant.INSTANCE_ADMIN,
                configured=True,
            )
            for group in sorted(self.admin_groups)
        )
        return admins + self.rules

    def access_until(self, now: datetime, *, refreshable: bool) -> datetime:
        """Return until when a check at ``now`` grants access.

        Args:
            now: When the memberships were checked.
            refreshable: Whether a refresh token lets them be checked again later.

        Returns:
            ``now`` plus the revalidation interval and the grace when refreshable; without a
            refresh token nothing can check again, so only the grace.
        """
        if refreshable:
            return now + self.revalidate_every + self.grace
        return now + self.grace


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

    def matches(self, memberships: Memberships, policies: Mapping[str, SignInPolicy]) -> bool:
        """Tell whether the rule applies to an account with these memberships.

        A rule applies only to accounts of its provider, while that provider is configured; a
        stored rule not at all while the provider takes only configured rules. GitHub names
        compare without case, as GitHub's do.

        Args:
            memberships: The account's provider, groups and roles.
            policies: The configured providers, by name (for ``group_prefix``).

        Returns:
            Whether it applies.
        """
        if self.source is RuleSource.EVERYONE:
            return True
        if self.provider is None:
            return self.value in memberships.groups
        policy = policies.get(self.provider)
        if (
            policy is None
            or memberships.provider != self.provider
            or (policy.configured_rules_only and not self.configured)
        ):
            return False
        if self.source is RuleSource.ROLE:
            return self.value in memberships.roles
        if self.source is RuleSource.GROUP:
            return f"{policy.group_prefix}{self.value}" in memberships.groups
        name = f"{policy.group_prefix}github:{self.value}".casefold()
        return policy.github and any(group.casefold() == name for group in memberships.groups)
