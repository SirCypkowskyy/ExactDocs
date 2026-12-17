"""The policy of one sign-in provider, and whether a role rule applies to an account."""

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta

from exactdocs.identity.constants import PROVIDER_NAME_PATTERN
from exactdocs.identity.models._accounts import Role
from exactdocs.identity.models._icons import BuiltInIcon, ProviderIcon
from exactdocs.identity.models._role_rules import Memberships, RoleRule, RuleGrant, RuleSource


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


def rule_matches(
    rule: RoleRule, memberships: Memberships, policies: Mapping[str, SignInPolicy]
) -> bool:
    """Tell whether the rule applies to an account with these memberships.

    The ``everyone`` rule applies to every account, local ones too, and a rule with no provider
    to any account holding its group. A provider's rule applies only to accounts of that
    provider, while it is configured; a stored rule not at all while the provider takes only
    configured rules. GitHub names compare without case, as GitHub's do.

    Args:
        rule: The role rule.
        memberships: The account's provider, groups and roles.
        policies: The configured providers, by name (for ``group_prefix``, ``github`` and
            ``configured_rules_only``).

    Returns:
        Whether it applies.
    """
    if rule.source is RuleSource.EVERYONE:
        return True
    if rule.provider is None:
        return rule.value in memberships.groups
    policy = policies.get(rule.provider)
    if (
        policy is None
        or memberships.provider != rule.provider
        or (policy.configured_rules_only and not rule.configured)
    ):
        return False
    if rule.source is RuleSource.ROLE:
        return rule.value in memberships.roles
    if rule.source is RuleSource.GROUP:
        return f"{policy.group_prefix}{rule.value}" in memberships.groups
    name = f"{policy.group_prefix}github:{rule.value}".casefold()
    return policy.github and any(group.casefold() == name for group in memberships.groups)
