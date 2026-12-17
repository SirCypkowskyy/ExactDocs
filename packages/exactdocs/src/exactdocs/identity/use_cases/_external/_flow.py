"""Steps of the external sign-in flow.

``configured`` looks up the provider for the use cases that start, finish or check an external
sign-in, and ``safe_return_to`` checks the way back for the ones that start one. ``exchange``,
``take_attempt``, ``link_identity`` and ``linked_sign_in`` are the callback's own steps: trading
the code, taking the attempt, linking an identity and signing in through a linked one.
"""

import hmac
import logging
import unicodedata
from collections.abc import Mapping
from datetime import datetime
from urllib.parse import urlsplit

from exactdocs.identity.constants import MAX_RETURN_TO_LENGTH
from exactdocs.identity.dtos import FinishExternalSignInCommand
from exactdocs.identity.errors import (
    ExternalSignInFailedError,
    IdentityLinkedElsewhereError,
    NotAllowedError,
    ProviderAccessRevokedError,
    ProviderAlreadyLinkedError,
    SignInCancelledError,
    UnknownSignInProviderError,
)
from exactdocs.identity.models import (
    Account,
    AccountId,
    ExternalGrant,
    ExternalIdentity,
    SignInAttempt,
    SignInPolicy,
    hash_token,
)
from exactdocs.identity.ports.driven import (
    ExternalIdentityRepository,
    SignInAttemptRepository,
    SignInProvider,
)
from exactdocs.identity.ports.driving import IdentifyCaller
from exactdocs.identity.use_cases._sign_in._sessions import external_access_ended
from exactdocs_kernel import Clock

logger = logging.getLogger(__name__)


def configured(
    providers: Mapping[str, SignInProvider], policies: Mapping[str, SignInPolicy], name: str
) -> tuple[SignInProvider, SignInPolicy]:
    """Return the configured provider of this name with its policy.

    Args:
        providers: The configured providers, by name.
        policies: Their policies, by name.
        name: The provider's name.

    Returns:
        The provider and its policy.

    Raises:
        UnknownSignInProviderError: No provider of this name is configured.
    """
    provider, policy = providers.get(name), policies.get(name)
    if provider is None or policy is None:
        raise UnknownSignInProviderError
    return provider, policy


async def exchange(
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


def safe_return_to(raw: str | None) -> str:
    """Return where to send the browser after an external sign-in: a same-origin path only.

    Anything else (an absolute URL, ``//host``, a backslash, a control character, the sign-in
    page itself) becomes ``/``, so the sign-in can never be used as an open redirect.

    Args:
        raw: The path the sign-in was started with, if any.

    Returns:
        ``raw`` when it is a path on this server, else ``/``.
    """
    if (
        not raw
        or not raw.startswith("/")
        or raw.startswith("//")
        or len(raw) > MAX_RETURN_TO_LENGTH
    ):
        return "/"
    if any(c == "\\" or unicodedata.category(c).startswith("C") for c in raw):
        return "/"
    parts = urlsplit(raw)
    if parts.scheme or parts.netloc or parts.path in {"/sign-in", "/setup"}:
        return "/"
    return raw


async def take_attempt(
    attempts: SignInAttemptRepository, clock: Clock, command: FinishExternalSignInCommand
) -> SignInAttempt:
    """Take the browser's attempt and check that this callback belongs to it.

    Args:
        attempts: Where started sign-ins wait for their callback.
        clock: The current time.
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
    attempt = await attempts.take(hash_token(command.binding.get_secret_value()))
    if attempt is None:
        logger.info("external sign-in refused: no attempt for this browser (or used already)")
        raise ExternalSignInFailedError
    state = (command.state or "").encode()
    if (
        attempt.provider != command.provider
        or not hmac.compare_digest(attempt.state.encode(), state)
        or attempt.is_expired(clock.now())
    ):
        logger.info("external sign-in refused: provider, state or age does not match")
        raise ExternalSignInFailedError
    return attempt


async def link_identity(
    provider: SignInProvider,
    policy: SignInPolicy,
    attempt: SignInAttempt,
    command: FinishExternalSignInCommand,
    session_token: str | None,
    *,
    identify_caller: IdentifyCaller,
    externals: ExternalIdentityRepository,
    clock: Clock,
) -> None:
    """Link the identity the provider vouches for to the account of the attempt's session.

    Linking an identity that is this account's already changes nothing.

    Args:
        provider: The provider's adapter.
        policy: Its policy.
        attempt: The link's attempt, taken.
        command: The callback.
        session_token: The caller's session token.
        identify_caller: Resolves the session a link comes back with to its account.
        externals: The links of external identities to accounts.
        clock: The current time.

    Raises:
        ExternalSignInFailedError: The callback comes from another session (or none).
        NotAllowedError: The provider puts the person in no allowed group.
        IdentityLinkedElsewhereError: The identity is linked to another account.
        ProviderAlreadyLinkedError: The account has another identity of the provider.
    """
    expected = (attempt.link_session_hash or "").encode()
    if not session_token or not hmac.compare_digest(hash_token(session_token).encode(), expected):
        logger.info("link through %s refused: the callback is another session's", policy.name)
        raise ExternalSignInFailedError
    account = await identify_caller(session_token)
    grant = await exchange(provider, policy, attempt, command)
    claims = grant.claims
    if not policy.admits(claims.groups):
        logger.info("link through %s refused: not in an allowed group", policy.name)
        raise NotAllowedError
    now = clock.now()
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
    outcome = await externals.link(identity)
    if outcome == "provider_taken":
        raise ProviderAlreadyLinkedError
    if outcome == "identity_taken":
        existing = await externals.get(claims.issuer, claims.subject)
        if existing is None or existing.account_id != account.id:
            raise IdentityLinkedElsewhereError
        logger.info("link through %s: the identity is this account's already", policy.name)
        return
    logger.info("an identity of %s was linked to an account", policy.name)


async def linked_sign_in(
    policy: SignInPolicy,
    link: ExternalIdentity,
    account: Account,
    grant: ExternalGrant,
    now: datetime,
    *,
    externals: ExternalIdentityRepository,
) -> Account:
    """Sign in through an identity linked from Account settings: it only opens the door.

    The account keeps its role and groups; an account created through another provider must
    still have access through that one (its origin).

    Args:
        policy: The provider's policy.
        link: The linked identity.
        account: Its account (enabled).
        grant: The validated claims (the refresh token is not kept).
        now: The current time.
        externals: The links of external identities to accounts.

    Returns:
        The account, as it is.

    Raises:
        NotAllowedError: The provider puts the person in no allowed group.
        ProviderAccessRevokedError: The account follows another provider, whose access ended.
    """
    if not policy.admits(grant.claims.groups):
        logger.info("external sign-in through %s refused: not in an allowed group", policy.name)
        raise NotAllowedError
    if await external_access_ended(externals, account, now):
        logger.info("sign-in through linked %s refused: the account's access ended", policy.name)
        raise ProviderAccessRevokedError
    await externals.record_linked_sign_in(link, now)
    return account
