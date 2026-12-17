"""Finding a configured identity provider and its policy by name."""

from collections.abc import Mapping

from exactdocs.identity.errors import UnknownSignInProviderError
from exactdocs.identity.models import SignInPolicy
from exactdocs.identity.ports.driven import SignInProvider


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
