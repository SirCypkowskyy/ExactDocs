"""ID tokens of sign-in providers, for MCP's OAuth."""

import logging
from collections.abc import Mapping
from dataclasses import dataclass

from exactdocs.identity.dtos import AccountSummary, ExternalTokenIdentity
from exactdocs.identity.errors import (
    AccountDisabledError,
    ExternalSignInFailedError,
    NoLinkedAccountError,
    NotAllowedError,
)
from exactdocs.identity.models import ExternalClaims, Memberships, Role, SignInPolicy
from exactdocs.identity.ports.driven import (
    AccountRepository,
    ExternalIdentityRepository,
    SignInProvider,
)
from exactdocs.identity.use_cases._external._providers import configured
from exactdocs.identity.use_cases._role_rules._in_force import RoleRules
from exactdocs.identity.use_cases._sign_in._sessions import record_activity
from exactdocs.identity.use_cases._usernames import username_candidates
from exactdocs_kernel import Clock

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, kw_only=True)
class IdentifyExternalTokenUseCase:
    """Implements ``ports.driving.IdentifyExternalToken``.

    The provider's adapter validates the ID token; the provider's policy then decides, as at a
    web sign-in, whether the person is admitted and with which role. A person linked to an
    account acts as it (a disabled one is refused); anyone else acts as ``<provider>:<subject>``,
    unless the provider creates no accounts (then they are refused). Nothing is created or
    changed: the MCP host's token is checked at every request, so a disabled account loses access
    at the next call; the groups come from the ID token, so a group change shows once the token
    expires and the host renews it. An identity the account's owner linked from Account settings
    only signs in: the account keeps its own role and groups, whatever the provider says.
    """

    providers: Mapping[str, SignInProvider]
    """The configured identity providers, by name."""
    policies: Mapping[str, SignInPolicy]
    """Their policies, by name."""
    accounts: AccountRepository
    """Where accounts are stored."""
    externals: ExternalIdentityRepository
    """The links of external identities to accounts."""
    clock: Clock
    """The current time, for the linked account's last activity."""
    rules: RoleRules | None = None
    """The role rules in force, for the role."""

    async def __call__(self, provider: str, token: str) -> ExternalTokenIdentity:
        """Validate the token and return who it acts as.

        Args:
            provider: The provider's name.
            token: The ID token.

        Returns:
            The caller and signed groups, with the role the policy gives those groups.

        Raises:
            AccountDisabledError: The linked account is disabled.
            ExternalSignInFailedError: The identity links an account that no longer exists.
            NotAllowedError: The provider puts the person in no allowed group.
            NoLinkedAccountError: No account is linked, and the provider creates none.
        """
        adapter, policy = configured(self.providers, self.policies, provider)
        claims = await adapter.verify_id_token(token)
        link = await self.externals.get(claims.issuer, claims.subject)
        account = None if link is None else await self.accounts.get_by_id(link.account_id)
        if link is not None and account is None:
            raise ExternalSignInFailedError
        if account is not None and account.is_disabled:
            raise AccountDisabledError
        if not policy.admits(claims.groups):
            logger.info("MCP OAuth through %s refused: not in an allowed group", policy.name)
            raise NotAllowedError
        if link is None and not policy.auto_create_users:
            logger.info("MCP OAuth through %s refused: no account is linked", policy.name)
            raise NoLinkedAccountError
        role = await _policy_role(self.rules, policy, claims)
        memberships = Memberships(
            provider=policy.name, groups=policy.stored_groups(claims.groups), roles=claims.roles
        )
        if account is not None and link is not None and not link.is_origin:
            # A linked identity only signs in: the account's own role and groups stand.
            role, memberships = account.role, await self.externals.memberships_of(account.id)
        if account is not None:
            await record_activity(self.accounts, account, self.clock.now())
            caller = AccountSummary(
                id=account.id,
                username=account.username.value,
                role=role,
                has_password=not account.is_external,
            )
        else:
            candidates = username_candidates(claims, policy.name)
            username = candidates[0].value if candidates else claims.subject
            caller = AccountSummary(
                id=f"{policy.name}:{claims.subject}", username=username, role=role
            )
        return ExternalTokenIdentity(
            account=caller,
            groups=memberships.groups,
            linked=link is not None,
            provider=memberships.provider,
            roles=memberships.roles,
        )


async def _policy_role(
    rules: RoleRules | None, policy: SignInPolicy, claims: ExternalClaims
) -> Role:
    """Return the account role a provider's claims give: its ``admin_groups`` and the rules.

    Args:
        rules: The role rules in force; ``None`` for ``admin_groups`` alone.
        policy: The provider's policy.
        claims: The validated claims.

    Returns:
        ``admin`` or ``user``.
    """
    if rules is None:
        return policy.role_for(claims.groups)
    return await rules.instance_role(
        Memberships(
            provider=policy.name, groups=policy.stored_groups(claims.groups), roles=claims.roles
        )
    )
