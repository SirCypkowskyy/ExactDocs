"""The URL a profile's calls go to: its own ``base_url``, or the one its kind and identity give."""

import re
from typing import Literal

import httpx2

from exactdocs.bootstrap.ai.constants import (
    AZURE_OPENAI_HOST,
    BEDROCK_HOST,
    DEFAULT_BASE_URLS,
    FOUNDRY_HOST,
    VERTEX_HOST,
)
from exactdocs.retrieval.errors import ProviderUnsupportedError
from exactdocs.retrieval.models import AnthropicPlatform, KeySource, ProviderKind, ProviderProfile


def base_url(profile: ProviderProfile) -> str:
    """Spell out the endpoint of a profile, never leaving it to an SDK's environment variable.

    Args:
        profile: The profile.

    Returns:
        The base URL its calls go to.

    Raises:
        ProviderUnsupportedError: For ``local``, which has no endpoint.
    """
    kind = profile.kind
    if kind is ProviderKind.ANTHROPIC:
        return _anthropic_base_url(profile)
    if kind is ProviderKind.GOOGLE_VERTEX:
        return profile.base_url or _vertex_base_url(
            profile, express=profile.key is not KeySource.NONE
        )
    if kind is ProviderKind.AZURE and profile.resource:
        return _official_url(profile, f"{profile.resource}.openai.azure.com", "", AZURE_OPENAI_HOST)
    if profile.base_url:
        return profile.base_url
    if kind.value in DEFAULT_BASE_URLS:
        return DEFAULT_BASE_URLS[kind.value]
    raise ProviderUnsupportedError(profile.name, f"kind {kind.value} has no endpoint")


def _anthropic_base_url(profile: ProviderProfile) -> str:
    """The endpoint of an ``anthropic`` profile on its platform.

    Args:
        profile: The profile.

    Returns:
        The base URL.
    """
    match profile.anthropic_platform:
        case AnthropicPlatform.API:
            return profile.base_url or DEFAULT_BASE_URLS["anthropic"]
        case AnthropicPlatform.VERTEX:
            return _vertex_base_url(profile, express=False) + "v1"
        case AnthropicPlatform.FOUNDRY:
            if profile.base_url:
                return profile.base_url
            host = f"{profile.resource}.services.ai.azure.com"
            return _official_url(profile, host, "/anthropic/", FOUNDRY_HOST)
        case AnthropicPlatform.BEDROCK:
            host = f"bedrock-runtime.{profile.location}.amazonaws.com"
            return _official_url(profile, host, "", BEDROCK_HOST)


def _vertex_base_url(profile: ProviderProfile, *, express: bool) -> str:
    """Vertex AI's endpoint for a location, as the Google and Anthropic SDKs derive it.

    Args:
        profile: The profile; its ``location`` is ``global``, ``us``, ``eu`` or a region.
        express: Vertex Express mode (a key, no location): the global endpoint.

    Returns:
        The base URL, ending in ``/``.
    """
    location = profile.location
    if (express and not location) or location in {"global", None}:
        host = "aiplatform.googleapis.com"
    elif location in {"us", "eu"}:
        host = f"aiplatform.{location}.rep.googleapis.com"
    else:
        host = f"{location}-aiplatform.googleapis.com"
    return _official_url(profile, host, "/", VERTEX_HOST)


def _official_url(
    profile: ProviderProfile,
    host: str,
    path: Literal["", "/", "/anthropic/"],
    official: re.Pattern[str],
) -> str:
    """Build a derived endpoint with a URL constructor, then check it is the provider's own.

    ``resource`` and ``location`` are single DNS labels already (``ProviderProfile``); this is
    the second guard: the constructor percent-encodes anything that could end the host, and the
    whole host must then match the provider's endpoint form exactly
    (``<resource>.openai.azure.com``, ``<resource>.services.ai.azure.com``,
    ``bedrock-runtime.<region>.amazonaws.com``, Vertex AI's ``aiplatform`` hosts), not just its
    domain, where customers own names too.

    Args:
        profile: The profile.
        host: The host, built from the profile's fields.
        path: The path (``/``, ``/anthropic/`` or ``""``).
        official: The provider's host form (``AZURE_OPENAI_HOST``, ``FOUNDRY_HOST``, ...).

    Returns:
        The URL.

    Raises:
        ProviderUnsupportedError: The host is not the provider's endpoint.
    """
    url = httpx2.URL(scheme="https", host=host, path=path or "/")
    if not official.fullmatch(url.host):
        reason = f"its endpoint {url.host} would not be the provider's own"
        raise ProviderUnsupportedError(profile.name, reason)
    text = str(url)
    return text if path else text.rstrip("/")
