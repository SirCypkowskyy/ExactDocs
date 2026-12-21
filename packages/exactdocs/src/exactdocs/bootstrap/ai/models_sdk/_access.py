"""How a profile is reached: its key, its Entra ID token, and the HTTP client its SDK gets."""

import logging
import os
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

import httpx2
from azure.core.credentials import TokenCredential
from azure.identity import (
    ChainedTokenCredential,
    EnvironmentCredential,
    ManagedIdentityCredential,
    WorkloadIdentityCredential,
    get_bearer_token_provider,
)

from exactdocs.bootstrap.ai.constants import AZURE_SCOPE, SDK_HEADER_VARIABLES
from exactdocs.bootstrap.ai.models_sdk._guard import Guard
from exactdocs.bootstrap.network.outbound import RoutedTransport, tls_verify
from exactdocs.retrieval.errors import ProviderUnsupportedError
from exactdocs.retrieval.models import KeySource, ProviderProfile
from exactdocs_kernel import OutboundNetwork, SealedTextUnreadableError

logger = logging.getLogger(__name__)


def without_sdk_header_variables() -> None:
    """Drop ``OPENAI_CUSTOM_HEADERS`` and ``ANTHROPIC_CUSTOM_HEADERS`` from this process.

    The OpenAI and Anthropic SDKs merge them into every client's headers *after* the key, in
    their constructors (also in ``copy``/``with_options``, which call the constructor again), so
    a credential there would replace each profile's own key, on every profile of that family.
    ExactDocs has no use for them, so they are removed before any SDK client is built.
    """
    for variable in SDK_HEADER_VARIABLES:
        if os.environ.pop(variable, None) is not None:
            logger.warning(
                "%s is set: ignored, so it cannot replace an AI provider's own key", variable
            )


def read_key(
    profile: ProviderProfile, environment_key: str | None, open_sealed: Callable[[str], str] | None
) -> str | None:
    """Produce the profile's key from where it lives.

    Args:
        profile: The profile.
        environment_key: The key bootstrap holds for an environment profile.
        open_sealed: Opens a sealed key (the secret box); ``None`` when there is none.

    Returns:
        The key, or ``None`` for a profile without one.

    Raises:
        ProviderUnsupportedError: The key cannot be produced (no secret box, no file).
    """
    match profile.key:
        case KeySource.NONE:
            return None
        case KeySource.ENVIRONMENT:
            return environment_key
        case KeySource.FILE:
            try:
                return Path(profile.key_file or "").read_text("utf-8").strip()
            except OSError:
                reason = "its api_key_file cannot be read"
                raise ProviderUnsupportedError(profile.name, reason) from None
        case KeySource.SEALED:
            if open_sealed is None or profile.sealed_key is None:
                reason = "its key is sealed and this process has no secret key to open it"
                raise ProviderUnsupportedError(profile.name, reason)
            try:
                return open_sealed(profile.sealed_key)
            except SealedTextUnreadableError:
                reason = (
                    "its stored key does not open with this secret key (it was changed); "
                    "store the key again"
                )
                raise ProviderUnsupportedError(profile.name, reason) from None


def http_client(
    profile: ProviderProfile,
    url: str,
    *,
    bearer: Callable[[], str] | None = None,
    instance_proxy: str | None = None,
    network: OutboundNetwork | None = None,
) -> httpx2.AsyncClient:
    """Build the profile's one HTTP client.

    Args:
        profile: The profile.
        url: Its endpoint; the client reaches nothing else.
        bearer: Signs every request with an Entra ID token (Claude on Foundry with Entra ID).
        instance_proxy: The instance's outbound proxy for the endpoint, given only when
            ``ai.use_instance_proxy`` is on and ``NO_PROXY`` does not list it; the profile's own
            ``proxy`` wins over it.
        network: The outbound settings: the CA bundle every connection trusts, and what a
            failure through the proxy is redacted with.

    Returns:
        A client with the proxy on its transport, the extra headers, no retries of its own (the
        SDK's are the one retry layer), an overall timeout and the host guard.
    """
    network = network or OutboundNetwork()
    proxy = profile.proxy or instance_proxy
    transport = RoutedTransport(
        route=lambda _: proxy, verify=tls_verify(network), retries=0, redact=network.redact
    )
    parts = httpx2.URL(url)
    guard = Guard(
        origin=(parts.scheme, parts.host, parts.port),
        own_headers=frozenset(name.lower() for name in profile.header_names),
        bearer=bearer,
    )
    return httpx2.AsyncClient(
        transport=transport,
        headers=dict(profile.headers),
        timeout=httpx2.Timeout(profile.request_timeout),
        trust_env=False,
        event_hooks={"request": [guard]},
    )


def entra_chain(
    profile: ProviderProfile, environ: Mapping[str, str], *, instance_proxy: str | None = None
) -> list[tuple[type[TokenCredential], dict[str, Any]]]:
    """The Entra ID credentials to try, in order, each with its arguments.

    A client secret or certificate (``AZURE_CLIENT_SECRET`` / ``AZURE_CLIENT_CERTIFICATE_PATH``),
    workload identity when its token file is configured, then managed identity: the identity
    the operator chose with ``auth = "entra"``. The developer tools (Azure CLI, PowerShell,
    VS Code) are not tried: a server never signs in as a person. The profile's ``proxy`` goes
    only to the credentials that call ``login.microsoftonline.com``; managed identity talks to a
    link-local or local endpoint (IMDS, ``IDENTITY_ENDPOINT``) that a proxy cannot reach.
    Without a ``proxy`` of the profile's own, the instance's outbound proxy goes there when
    ``ai.use_instance_proxy`` is on (``instance_proxy``).

    Args:
        profile: The profile.
        environ: The process environment (the Entra ID variables).
        instance_proxy: The instance's proxy for Entra ID, when profiles use it.

    Returns:
        ``(credential class, keyword arguments)`` pairs.
    """
    proxy = profile.proxy or instance_proxy
    via_proxy: dict[str, Any] = {"proxies": {"http": proxy, "https": proxy}} if proxy else {}
    chain: list[tuple[type[TokenCredential], dict[str, Any]]] = [(EnvironmentCredential, via_proxy)]
    if environ.get("AZURE_FEDERATED_TOKEN_FILE"):
        chain.append((WorkloadIdentityCredential, via_proxy))
    # A user-assigned identity is chosen by AZURE_CLIENT_ID, as DefaultAzureCredential does;
    # a bare ManagedIdentityCredential would ask IMDS for the system-assigned one instead.
    client_id = environ.get("AZURE_CLIENT_ID")
    chain.append((ManagedIdentityCredential, {"client_id": client_id} if client_id else {}))
    return chain


def entra_token_provider(
    profile: ProviderProfile, *, instance_proxy: str | None = None
) -> Callable[[], str]:
    """Entra ID tokens through the sync credentials (``azure.identity.aio`` would need aiohttp).

    Built once per profile (``models`` keeps it on the endpoint), so its token cache lives
    as long as the profile: Entra ID or the managed-identity endpoint is asked again only when
    the token is about to expire, about once an hour.

    Args:
        profile: The profile.
        instance_proxy: The instance's proxy for Entra ID, when profiles use it.

    Returns:
        A callable returning a bearer token.
    """
    chain = entra_chain(profile, os.environ, instance_proxy=instance_proxy)
    credentials = [kind(**arguments) for kind, arguments in chain]
    return get_bearer_token_provider(ChainedTokenCredential(*credentials), AZURE_SCOPE)
