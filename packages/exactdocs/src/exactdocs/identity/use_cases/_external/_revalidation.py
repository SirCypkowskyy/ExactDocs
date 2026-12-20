"""Checking again, with their providers, the external identities that are due."""

import logging
from collections.abc import Mapping
from dataclasses import dataclass, replace
from typing import Literal

from exactdocs.identity.constants import REVALIDATION_BATCH, REVALIDATION_LEASE
from exactdocs.identity.dtos import RevalidationReport
from exactdocs.identity.errors import (
    ExternalSignInFailedError,
    LastOperatorError,
    ProviderAccessRevokedError,
    ProviderUnavailableError,
)
from exactdocs.identity.models import ExternalGrant, ExternalIdentity, SignInPolicy
from exactdocs.identity.ports.driven import (
    AccountRepository,
    ExternalIdentityRepository,
    SecretBox,
    SessionRepository,
    SignInProvider,
)
from exactdocs.identity.use_cases._role_rules._in_force import RoleRules
from exactdocs.identity.use_cases._role_rules._resolution import sign_in_rules
from exactdocs_kernel import Clock, SealedTextUnreadableError

logger = logging.getLogger(__name__)

type _Outcome = Literal["extended", "revoked", "unreachable", "superseded"]


@dataclass(frozen=True, slots=True, kw_only=True)
class RevalidateExternalAccountsUseCase:
    """Implements ``ports.driving.RevalidateExternalAccounts``.

    Each due link (``next_check_at`` passed, a refresh token stored) is claimed with a lease, so
    processes sharing a database share the work, then refreshed with its provider: still allowed
    moves ``access_until`` forward and refreshes groups and role; a refused token or a lost
    membership ends the account's access and its sessions; an unreachable provider leaves
    ``access_until`` as it is (access ends once it passes, failing closed) and the link is
    tried again after the lease.

    An extension is stored only if the link is still as it was claimed (see
    ``ExternalIdentityRepository.record_revalidation``): a disable, revocation or sign-in that
    happened while the provider answered wins, and the answer is counted as ``superseded``.
    Ending access is not conditional: at worst it ends a session a concurrent sign-in just
    started, which fails closed.
    """

    providers: Mapping[str, SignInProvider]
    """The configured identity providers, by name."""
    policies: Mapping[str, SignInPolicy]
    """Their policies, by name."""
    accounts: AccountRepository
    """Where accounts are stored."""
    externals: ExternalIdentityRepository
    """The links of external identities to accounts."""
    sessions: SessionRepository
    """Where browser sessions are stored."""
    box: SecretBox
    """Opens the stored refresh tokens and seals rotated ones."""
    clock: Clock
    """The current time."""
    rules: RoleRules | None = None
    """The role rules in force, for the role."""

    async def __call__(self) -> RevalidationReport:
        """Check every due link, a batch at a time, until none is due.

        Returns:
            How many were extended, revoked and left as they were.
        """
        counts: dict[_Outcome, int] = {
            "extended": 0,
            "revoked": 0,
            "unreachable": 0,
            "superseded": 0,
        }
        while True:
            now = self.clock.now()
            due = await self.externals.claim_due(
                now, lease_until=now + REVALIDATION_LEASE, limit=REVALIDATION_BATCH
            )
            for link in due:
                try:
                    counts[await self._check(link)] += 1
                except Exception:  # one link must not stop the rest
                    logger.exception("revalidating an external identity failed; retried later")
            if len(due) < REVALIDATION_BATCH:
                return RevalidationReport(**counts)

    async def _check(self, link: ExternalIdentity) -> _Outcome:
        """Check one link with its provider and record the outcome.

        Args:
            link: The claimed link.

        Returns:
            ``extended``, ``revoked``, ``unreachable`` or ``superseded``.
        """
        found = await self._refresh(link)
        if found == "unreachable":
            return found
        if found is None:
            return await self._revoke(link)
        policy, grant, refresh_token = found
        claims = grant.claims
        if claims.subject != link.subject or claims.issuer != link.issuer:
            return await self._revoke(link)
        if not policy.admits(claims.groups):
            logger.info("an account left the allowed groups of %s: access ended", policy.name)
            return await self._revoke(link)
        return await self._extend(link, policy, grant, refresh_token)

    async def _extend(
        self, link: ExternalIdentity, policy: SignInPolicy, grant: ExternalGrant, refresh_token: str
    ) -> _Outcome:
        """Store fresh claims unless the link changed or the last admin would be lost.

        Args:
            link: Claimed origin.
            policy: Provider policy.
            grant: Newly verified claims.
            refresh_token: Current token when the provider did not rotate it.

        Returns:
            Extended, superseded or revoked.
        """
        claims = grant.claims
        now = self.clock.now()
        try:
            stored = await self.externals.record_revalidation(
                link,
                replace(
                    link,
                    sealed_tokens=self.box.seal(grant.refresh_token or refresh_token),
                    checked_at=now,
                    next_check_at=now + policy.revalidate_every,
                    access_until=policy.access_until(now, refreshable=True),
                ),
                role_policy=sign_in_rules(self.rules, policy, claims),
                groups=policy.stored_groups(claims.groups),
                roles=claims.roles,
            )
        except LastOperatorError:
            return await self._revoke(link)
        if not stored:
            # A disable, a revocation or a sign-in changed the link while the provider
            # answered: its state is newer than this answer, so the answer is dropped.
            logger.info("an external identity changed during its revalidation: answer dropped")
            return "superseded"
        return "extended"

    async def _refresh(
        self, link: ExternalIdentity
    ) -> tuple[SignInPolicy, ExternalGrant, str] | Literal["unreachable"] | None:
        """Ask the link's provider for the person's current claims with the stored token.

        Args:
            link: The claimed link.

        Returns:
            The provider's policy, the fresh grant and the refresh token used; ``unreachable``
            when the provider cannot be reached; ``None`` when access must end (the provider is
            no longer configured, the account is disabled or gone, the token does not open or
            the provider refused it).
        """
        provider = self.providers.get(link.provider)
        policy = self.policies.get(link.provider)
        if provider is None or policy is None or link.sealed_tokens is None:
            logger.warning("sign-in provider %r is not configured: access ended", link.provider)
            return None
        account = await self.accounts.get_by_id(link.account_id)
        if account is None or account.is_disabled:
            return None
        try:
            refresh_token = self.box.open(link.sealed_tokens)
        except SealedTextUnreadableError:
            logger.warning("an external identity's refresh token does not open: access ended")
            return None
        try:
            grant = await provider.refresh(refresh_token, subject=link.subject)
        except ProviderUnavailableError:
            logger.warning(
                "sign-in provider %s unreachable; access kept until it ends", policy.name
            )
            return "unreachable"
        except ProviderAccessRevokedError, ExternalSignInFailedError:
            logger.info("sign-in provider %s refused a refresh: access ended", policy.name)
            return None
        return policy, grant, refresh_token

    async def _revoke(self, link: ExternalIdentity) -> Literal["revoked"]:
        """End the link's access now and the account's sessions.

        Args:
            link: The link.

        Returns:
            ``revoked``.
        """
        await self.externals.revoke(link.account_id, self.clock.now())
        await self.sessions.delete_for_account(link.account_id)
        return "revoked"
