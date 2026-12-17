"""The provider's callback: finishing an external sign-in or an account link."""

import hmac
import logging
from collections.abc import Mapping
from dataclasses import dataclass

from exactdocs.identity.dtos import (
    AccountSummary,
    ExternalSignInResult,
    FinishExternalSignInCommand,
)
from exactdocs.identity.errors import (
    ExternalSignInFailedError,
    IdentityLinkedElsewhereError,
    LinkRefusedError,
    NotAllowedError,
    ProviderAlreadyLinkedError,
    SignInCancelledError,
)
from exactdocs.identity.models import (
    AccountId,
    ExternalGrant,
    ExternalIdentity,
    SignInAttempt,
    SignInPolicy,
    hash_token,
)
from exactdocs.identity.ports.driven import (
    AccountRepository,
    ExternalIdentityRepository,
    SessionRepository,
    SignInAttemptRepository,
    SignInProvider,
)
from exactdocs.identity.ports.driving import IdentifyCaller
from exactdocs.identity.use_cases._external._identities import IdentityAccounts
from exactdocs.identity.use_cases._external._providers import configured
from exactdocs.identity.use_cases._sign_in._sessions import record_activity, start_session
from exactdocs_kernel import Clock, DomainError

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, kw_only=True)
class FinishExternalSignInUseCase:
    """Implements ``ports.driving.FinishExternalSignIn``.

    The callback must come from the browser that started the attempt (its binding cookie), with
    the attempt's ``state``, within ``SIGN_IN_ATTEMPT_LIFETIME``, through the same provider; the
    attempt is taken (deleted) before anything else, so a callback works once at most. Then the
    provider's adapter exchanges the code with the attempt's PKCE verifier and validates the ID
    token (with the attempt's ``nonce``). The identity reaches its account by (issuer, subject)
    only; a first sign-in creates an account, never taking over one by name (unless the provider
    creates no accounts: then an identity no account has linked is refused).

    An attempt started by ``StartAccountLink`` must also come back from the session that started
    it (the caller's session token hashes to the attempt's ``link_session_hash``); the identity is
    then linked to that session's account, and nobody is signed in.
    """

    providers: Mapping[str, SignInProvider]
    """The configured identity providers, by name."""
    policies: Mapping[str, SignInPolicy]
    """Their policies, by name."""
    attempts: SignInAttemptRepository
    """Where started sign-ins wait for their callback."""
    accounts: AccountRepository
    """Where accounts are stored."""
    externals: ExternalIdentityRepository
    """The links of external identities to accounts."""
    sessions: SessionRepository
    """Where browser sessions are stored."""
    identify_caller: IdentifyCaller
    """Resolves the session a link comes back with to its account."""
    clock: Clock
    """The current time."""
    identities: IdentityAccounts
    """Finds, creates or refuses the account the identity signs into."""

    async def __call__(
        self, command: FinishExternalSignInCommand, previous_token: str | None = None
    ) -> ExternalSignInResult:
        """Check the callback, find or create the account and start a session (or link).

        Args:
            command: The callback and the browser's binding.
            previous_token: The caller's current session token, if any.

        Returns:
            The new session (none after a link), and where to send the browser.

        Raises:
            LinkRefusedError: A link was refused, after its attempt was found.
        """
        provider, policy = configured(self.providers, self.policies, command.provider)
        attempt = await self._take_attempt(command)
        if attempt.link_session_hash is not None:
            try:
                await self._link(provider, policy, attempt, command, previous_token)
            except DomainError as refusal:
                raise LinkRefusedError(refusal, attempt.return_to) from refusal
            return ExternalSignInResult(
                session=None, return_to=attempt.return_to, linked=policy.name
            )
        grant = await _exchange(provider, policy, attempt, command)
        account = await self.identities.account_for(policy, grant)
        await record_activity(self.accounts, account, self.clock.now())
        session = await start_session(
            self.sessions, self.clock, AccountSummary.from_model(account), previous_token
        )
        return ExternalSignInResult(session=session, return_to=attempt.return_to)

    async def _link(
        self,
        provider: SignInProvider,
        policy: SignInPolicy,
        attempt: SignInAttempt,
        command: FinishExternalSignInCommand,
        session_token: str | None,
    ) -> None:
        """Link the identity the provider vouches for to the account of the attempt's session.

        Linking an identity that is this account's already changes nothing.

        Args:
            provider: The provider's adapter.
            policy: Its policy.
            attempt: The link's attempt, taken.
            command: The callback.
            session_token: The caller's session token.

        Raises:
            ExternalSignInFailedError: The callback comes from another session (or none).
            NotAllowedError: The provider puts the person in no allowed group.
            IdentityLinkedElsewhereError: The identity is linked to another account.
            ProviderAlreadyLinkedError: The account has another identity of the provider.
        """
        expected = (attempt.link_session_hash or "").encode()
        if not session_token or not hmac.compare_digest(
            hash_token(session_token).encode(), expected
        ):
            logger.info("link through %s refused: the callback is another session's", policy.name)
            raise ExternalSignInFailedError
        account = await self.identify_caller(session_token)
        grant = await _exchange(provider, policy, attempt, command)
        claims = grant.claims
        if not policy.admits(claims.groups):
            logger.info("link through %s refused: not in an allowed group", policy.name)
            raise NotAllowedError
        now = self.clock.now()
        identity = ExternalIdentity(
            issuer=claims.issuer,
            subject=claims.subject,
            account_id=AccountId(account.id),
            provider=policy.name,
            signed_in_at=now,
            checked_at=now,
            next_check_at=now,
            access_until=now,
            linked_at=now,
        )
        outcome = await self.externals.link(identity)
        if outcome == "provider_taken":
            raise ProviderAlreadyLinkedError
        if outcome == "identity_taken":
            existing = await self.externals.get(claims.issuer, claims.subject)
            if existing is None or existing.account_id != account.id:
                raise IdentityLinkedElsewhereError
            logger.info("link through %s: the identity is this account's already", policy.name)
            return
        logger.info("an identity of %s was linked to an account", policy.name)

    async def _take_attempt(self, command: FinishExternalSignInCommand) -> SignInAttempt:
        """Take the browser's attempt and check that this callback belongs to it.

        Args:
            command: The callback and the browser's binding.

        Returns:
            The attempt, now deleted.

        Raises:
            ExternalSignInFailedError: No binding, no attempt for it (never started, or used
                already), another provider, a ``state`` that does not match, or too late.
        """
        if command.binding is None:
            logger.info("external sign-in refused: the browser sent no binding cookie")
            raise ExternalSignInFailedError
        attempt = await self.attempts.take(hash_token(command.binding.get_secret_value()))
        if attempt is None:
            logger.info("external sign-in refused: no attempt for this browser (or used already)")
            raise ExternalSignInFailedError
        state = (command.state or "").encode()
        if (
            attempt.provider != command.provider
            or not hmac.compare_digest(attempt.state.encode(), state)
            or attempt.is_expired(self.clock.now())
        ):
            logger.info("external sign-in refused: provider, state or age does not match")
            raise ExternalSignInFailedError
        return attempt


async def _exchange(
    provider: SignInProvider,
    policy: SignInPolicy,
    attempt: SignInAttempt,
    command: FinishExternalSignInCommand,
) -> ExternalGrant:
    """Trade the callback's code for the validated claims, unless the provider answered an error.

    Args:
        provider: The provider's adapter.
        policy: Its policy.
        attempt: The attempt the callback belongs to (its PKCE verifier and nonce).
        command: The callback.

    Returns:
        The claims and the refresh token.

    Raises:
        SignInCancelledError: The provider answered with an error instead of a code.
        ExternalSignInFailedError: No code came back.
    """
    if command.error is not None:
        logger.info("external sign-in through %s: the provider answered an error", policy.name)
        raise SignInCancelledError
    if not command.code:
        raise ExternalSignInFailedError
    return await provider.exchange(
        code=command.code, code_verifier=attempt.code_verifier, nonce=attempt.nonce
    )
