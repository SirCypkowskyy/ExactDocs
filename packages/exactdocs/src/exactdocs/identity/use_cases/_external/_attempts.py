"""Starting an external sign-in or an account link: the attempt that waits for the callback."""

import secrets
from collections.abc import Mapping
from dataclasses import dataclass

from pydantic import SecretStr

from exactdocs.identity.constants import (
    ACCOUNT_PAGE,
    CODE_VERIFIER_BYTES,
    SIGN_IN_ATTEMPT_LIFETIME,
    SIGN_IN_SECRET_BYTES,
)
from exactdocs.identity.dtos import (
    AccountSummary,
    ExternalSignInStart,
    StartAccountLinkCommand,
    StartExternalSignInCommand,
)
from exactdocs.identity.errors import NotSignedInError, ProviderAlreadyLinkedError
from exactdocs.identity.models import (
    AccountId,
    SignInAttempt,
    SignInPolicy,
    hash_token,
    safe_return_to,
)
from exactdocs.identity.ports.driven import (
    ExternalIdentityRepository,
    SignInAttemptRepository,
    SignInProvider,
)
from exactdocs.identity.use_cases._external._providers import _configured
from exactdocs_kernel import Clock


@dataclass(frozen=True, slots=True, kw_only=True)
class StartExternalSignInUseCase:
    """Implements ``ports.driving.StartExternalSignIn``."""

    providers: Mapping[str, SignInProvider]
    """The configured identity providers, by name."""
    policies: Mapping[str, SignInPolicy]
    """Their policies, by name."""
    attempts: SignInAttemptRepository
    """Where started sign-ins wait for their callback."""
    clock: Clock
    """The current time."""

    async def __call__(self, command: StartExternalSignInCommand) -> ExternalSignInStart:
        """Create a sign-in attempt and return where to send the browser (see ``_begin``).

        Args:
            command: The provider and where to go once signed in.

        Returns:
            The provider's authorization URL and the binding for the browser.
        """
        provider, policy = _configured(self.providers, self.policies, command.provider)
        return await _begin(
            provider,
            policy,
            attempts=self.attempts,
            clock=self.clock,
            return_to=safe_return_to(command.return_to),
        )


async def _begin(
    provider: SignInProvider,
    policy: SignInPolicy,
    *,
    attempts: SignInAttemptRepository,
    clock: Clock,
    return_to: str,
    link_session_hash: str | None = None,
) -> ExternalSignInStart:
    """Store a new attempt (a sign-in, or a link) and return where to send the browser.

    The attempt holds fresh random ``state``, ``nonce`` and PKCE verifier, and is keyed by the
    hash of a random browser binding: the browser gets the binding as a cookie, the provider gets
    only ``state``, ``nonce`` and the verifier's S256 challenge.

    Args:
        provider: The provider's adapter.
        policy: Its policy.
        attempts: Where started attempts wait for their callback.
        clock: The current time.
        return_to: Where the browser goes afterwards (a same-origin path, checked already).
        link_session_hash: For a link, the hash of the session that starts it.

    Returns:
        The provider's authorization URL and the binding for the browser.
    """
    binding = secrets.token_urlsafe(SIGN_IN_SECRET_BYTES)
    attempt = SignInAttempt(
        binding_hash=hash_token(binding),
        provider=policy.name,
        state=secrets.token_urlsafe(SIGN_IN_SECRET_BYTES),
        nonce=secrets.token_urlsafe(SIGN_IN_SECRET_BYTES),
        code_verifier=secrets.token_urlsafe(CODE_VERIFIER_BYTES),
        return_to=return_to,
        created_at=clock.now(),
        link_session_hash=link_session_hash,
    )
    # First the provider (it may be down): nothing is stored for a sign-in that cannot start.
    url = await provider.authorization_url(
        state=attempt.state, nonce=attempt.nonce, code_verifier=attempt.code_verifier
    )
    await attempts.add(attempt, expired_before=attempt.created_at - SIGN_IN_ATTEMPT_LIFETIME)
    return ExternalSignInStart(
        redirect_url=url,
        binding=SecretStr(binding),
        max_age=int(SIGN_IN_ATTEMPT_LIFETIME.total_seconds()),
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class StartAccountLinkUseCase:
    """Implements ``ports.driving.StartAccountLink``."""

    providers: Mapping[str, SignInProvider]
    """The configured identity providers, by name."""
    policies: Mapping[str, SignInPolicy]
    """Their policies, by name."""
    attempts: SignInAttemptRepository
    """Where started attempts wait for their callback."""
    externals: ExternalIdentityRepository
    """The identities linked to accounts."""
    clock: Clock
    """The current time."""

    async def __call__(
        self, account: AccountSummary, command: StartAccountLinkCommand, session_token: str | None
    ) -> ExternalSignInStart:
        """Store a link attempt bound to the browser and to this session, as a sign-in's.

        Args:
            account: The signed-in account.
            command: The provider and where to come back to (default: Account settings).
            session_token: The session the link is started from.

        Returns:
            The provider's authorization URL and the binding for the browser.

        Raises:
            NotSignedInError: No session to bind the link to (e.g. signed in by Cloudflare
                Access only).
            ProviderAlreadyLinkedError: The account has an identity of the provider already.
        """
        provider, policy = _configured(self.providers, self.policies, command.provider)
        if not session_token:
            raise NotSignedInError
        links = await self.externals.list_for_account(AccountId(account.id))
        if any(link.provider == policy.name for link in links):
            raise ProviderAlreadyLinkedError
        return await _begin(
            provider,
            policy,
            attempts=self.attempts,
            clock=self.clock,
            return_to=safe_return_to(command.return_to or ACCOUNT_PAGE),
            link_session_hash=hash_token(session_token),
        )
