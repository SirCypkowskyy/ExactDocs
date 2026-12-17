"""Calls to a configured sign-in provider that several use cases share."""

import logging
from collections.abc import Mapping

from exactdocs.identity.dtos import FinishExternalSignInCommand
from exactdocs.identity.errors import (
    ExternalSignInFailedError,
    SignInCancelledError,
    UnknownSignInProviderError,
)
from exactdocs.identity.models import ExternalGrant, SignInAttempt, SignInPolicy
from exactdocs.identity.ports.driven import SignInProvider

logger = logging.getLogger(__name__)


def _configured(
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
