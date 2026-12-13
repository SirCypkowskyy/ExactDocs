from exactdocs.retrieval.dtos import ProviderOut, SaveProviderCommand
from exactdocs.retrieval.models import KeySource, ProfileOrigin, ProviderKind, ProviderProfile
from exactdocs.retrieval.use_cases._providers._ai_providers import AiProviders


def profile_from(
    command: SaveProviderCommand, key: KeySource, sealed_key: str | None
) -> ProviderProfile:
    """Build a stored profile from a REST command.

    Args:
        command: The command.
        key: Where its key comes from (``none`` or ``sealed``).
        sealed_key: The sealed key, if any.

    Returns:
        The profile (``InvalidProviderError`` when it is not valid for its kind).
    """
    return ProviderProfile(
        name=command.name,
        kind=ProviderKind.parse(command.name, command.kind),
        origin=ProfileOrigin.API,
        base_url=command.base_url,
        key=key,
        sealed_key=sealed_key,
        headers=tuple(command.headers.items()),
        proxy=command.proxy,
        request_timeout=command.request_timeout,
        max_retries=command.max_retries,
        api_version=command.api_version,
        project=command.project,
        location=command.location,
        credentials_file=command.credentials_file,
        adc=command.credentials == "adc",
        platform=command.platform,
        auth=command.auth,
        resource=command.resource,
    )


def provider_out(providers: AiProviders, profile: ProviderProfile) -> ProviderOut:
    """Describe a profile with the roles that use it.

    Args:
        providers: The instance's AI configuration.
        profile: The profile.

    Returns:
        Its description, without secrets.
    """
    return ProviderOut.from_model(
        profile, providers.roles_using(profile.name), providers.factory.unsupported(profile)
    )
