"""The SDK clients and pydantic-ai providers of each kind, built from explicit values only."""

import asyncio
import importlib
from collections.abc import Callable

import google.auth
from anthropic import AsyncAnthropic, AsyncAnthropicVertex
from google.auth.credentials import Credentials
from google.genai.types import HttpRetryOptions
from google.oauth2 import service_account
from openai import AsyncAzureOpenAI, AsyncOpenAI
from pydantic_ai.models import Model
from pydantic_ai.models.anthropic import AnthropicModel
from pydantic_ai.providers import Provider
from pydantic_ai.providers.alibaba import AlibabaProvider
from pydantic_ai.providers.anthropic import AnthropicProvider
from pydantic_ai.providers.azure import AzureProvider
from pydantic_ai.providers.cerebras import CerebrasProvider
from pydantic_ai.providers.deepseek import DeepSeekProvider
from pydantic_ai.providers.fireworks import FireworksProvider
from pydantic_ai.providers.google import GoogleProvider
from pydantic_ai.providers.google_cloud import GoogleCloudProvider
from pydantic_ai.providers.heroku import HerokuProvider
from pydantic_ai.providers.litellm import LiteLLMProvider
from pydantic_ai.providers.moonshotai import MoonshotAIProvider
from pydantic_ai.providers.nebius import NebiusProvider
from pydantic_ai.providers.ollama import OllamaProvider
from pydantic_ai.providers.openai import OpenAIProvider
from pydantic_ai.providers.openrouter import OpenRouterProvider
from pydantic_ai.providers.ovhcloud import OVHcloudProvider
from pydantic_ai.providers.sambanova import SambaNovaProvider
from pydantic_ai.providers.together import TogetherProvider
from pydantic_ai.providers.vercel import VercelProvider
from pydantic_ai.providers.vllm import VLLMProvider
from pydantic_ai.settings import ModelSettings

from exactdocs.bootstrap.ai.constants import GOOGLE_SCOPE, NO_KEY
from exactdocs.bootstrap.ai.endpoint import Endpoint
from exactdocs.bootstrap.ai.models_sdk._access import without_sdk_header_variables
from exactdocs.retrieval.models import AnthropicPlatform, ProviderKind, ProviderProfile


def _openai_client(endpoint: Endpoint) -> AsyncOpenAI:
    """An OpenAI SDK client on the endpoint, with every value explicit.

    Args:
        endpoint: The profile's endpoint.

    Returns:
        The client.
    """
    without_sdk_header_variables()
    profile = endpoint.profile
    return AsyncOpenAI(
        base_url=endpoint.base_url,
        api_key=endpoint.key or NO_KEY,
        http_client=endpoint.client,
        max_retries=profile.max_retries,
        timeout=profile.request_timeout,
    )


def _azure_client(endpoint: Endpoint) -> AsyncAzureOpenAI:
    """Azure OpenAI with an explicit endpoint, API version, and a key or an Entra ID token.

    Args:
        endpoint: The profile's endpoint.

    Returns:
        The client.
    """
    without_sdk_header_variables()
    profile = endpoint.profile
    if endpoint.token_provider is not None:
        return AsyncAzureOpenAI(
            azure_endpoint=endpoint.base_url,
            api_version=profile.api_version,
            azure_ad_token_provider=endpoint.token_provider,
            http_client=endpoint.client,
            max_retries=profile.max_retries,
            timeout=profile.request_timeout,
        )
    return AsyncAzureOpenAI(
        azure_endpoint=endpoint.base_url,
        api_version=profile.api_version,
        api_key=endpoint.key or NO_KEY,
        http_client=endpoint.client,
        max_retries=profile.max_retries,
        timeout=profile.request_timeout,
    )


def _openai_providers() -> dict[ProviderKind, Callable[..., Provider[AsyncOpenAI]]]:
    """pydantic-ai's provider class of each OpenAI-API kind (the rest use ``OpenAIProvider``).

    GitHub Models uses ``OpenAIProvider``: pydantic-ai 2.60 deprecates its own provider.

    Returns:
        The provider class by kind.
    """
    return {
        ProviderKind.OPENROUTER: OpenRouterProvider,
        ProviderKind.OLLAMA: OllamaProvider,
        ProviderKind.VLLM: VLLMProvider,
        ProviderKind.LITELLM: LiteLLMProvider,
        ProviderKind.DEEPSEEK: DeepSeekProvider,
        ProviderKind.TOGETHER: TogetherProvider,
        ProviderKind.FIREWORKS: FireworksProvider,
        ProviderKind.CEREBRAS: CerebrasProvider,
        ProviderKind.VERCEL: VercelProvider,
        ProviderKind.MOONSHOTAI: MoonshotAIProvider,
        ProviderKind.HEROKU: HerokuProvider,
        ProviderKind.NEBIUS: NebiusProvider,
        ProviderKind.OVHCLOUD: OVHcloudProvider,
        ProviderKind.SAMBANOVA: SambaNovaProvider,
        ProviderKind.ALIBABA: AlibabaProvider,
    }


def openai_provider(endpoint: Endpoint) -> Provider[AsyncOpenAI]:
    """pydantic-ai's provider of the kind, on a client built here.

    Args:
        endpoint: The profile's endpoint.

    Returns:
        The provider.
    """
    kind = endpoint.profile.kind
    if kind is ProviderKind.AZURE:
        return AzureProvider(openai_client=_azure_client(endpoint))
    provider = _openai_providers().get(kind, OpenAIProvider)
    return provider(openai_client=_openai_client(endpoint))


async def _google_credentials(profile: ProviderProfile) -> Credentials | None:
    """Google credentials from the profile's service-account file, or ADC when it says ``adc``.

    Args:
        profile: The profile.

    Returns:
        The credentials; ``None`` for Vertex Express mode (a key).
    """
    if profile.credentials_file:
        path = profile.credentials_file
        return await asyncio.to_thread(
            service_account.Credentials.from_service_account_file, path, scopes=[GOOGLE_SCOPE]
        )
    if profile.adc:
        credentials, _ = await asyncio.to_thread(google.auth.default, scopes=[GOOGLE_SCOPE])
        return credentials
    return None


async def google_provider(endpoint: Endpoint) -> GoogleProvider | GoogleCloudProvider:
    """pydantic-ai's Google provider with explicit key, or project, location and credentials.

    Args:
        endpoint: The profile's endpoint.

    Returns:
        The provider.
    """
    profile = endpoint.profile
    retries = HttpRetryOptions(attempts=profile.max_retries + 1)
    if profile.kind is ProviderKind.GOOGLE:
        return GoogleProvider(
            api_key=endpoint.key or NO_KEY,
            http_client=endpoint.client,
            base_url=endpoint.base_url,
            retry_options=retries,
        )
    credentials = await _google_credentials(profile)
    if credentials is None:  # Vertex Express mode
        return GoogleCloudProvider(
            api_key=endpoint.key or NO_KEY,
            http_client=endpoint.client,
            base_url=endpoint.base_url,
            retry_options=retries,
        )
    return GoogleCloudProvider(
        credentials=credentials,
        project=profile.project,
        location=profile.location,
        http_client=endpoint.client,
        base_url=endpoint.base_url,
        retry_options=retries,
    )


async def anthropic_client(
    endpoint: Endpoint,
) -> AsyncAnthropic | AsyncAnthropicVertex:
    """The Anthropic SDK client of the profile's platform, every value explicit.

    Args:
        endpoint: The profile's endpoint.

    Returns:
        The client of the Anthropic API (or a key-signed Foundry endpoint, which takes the
        Anthropic API's `x-api-key`), Vertex AI or Azure AI Foundry with Entra ID.
    """
    without_sdk_header_variables()
    profile = endpoint.profile
    match profile.anthropic_platform:
        case AnthropicPlatform.VERTEX:
            return AsyncAnthropicVertex(
                project_id=profile.project or "",
                region=profile.location or "",
                base_url=endpoint.base_url,
                credentials=await _google_credentials(profile),
                http_client=endpoint.client,
                max_retries=profile.max_retries,
                timeout=profile.request_timeout,
            )
        case AnthropicPlatform.FOUNDRY if endpoint.token_provider is not None:
            # Not AsyncAnthropicFoundry: it reads ANTHROPIC_FOUNDRY_RESOURCE and _BASE_URL even
            # when given the other, and then fails or goes elsewhere. The profile's client signs
            # every request with a fresh Entra ID token (`http_client(bearer=...)`); this
            # placeholder only keeps the SDK from looking for a key of its own.
            return AsyncAnthropic(
                auth_token=NO_KEY,
                base_url=endpoint.base_url,
                http_client=endpoint.client,
                max_retries=profile.max_retries,
                timeout=profile.request_timeout,
            )
        case _:
            return AsyncAnthropic(
                api_key=endpoint.key or NO_KEY,
                base_url=endpoint.base_url,
                http_client=endpoint.client,
                max_retries=profile.max_retries,
                timeout=profile.request_timeout,
            )


def bedrock_model(endpoint: Endpoint, model: str, settings: ModelSettings | None) -> Model:
    """Claude on Bedrock, only with boto3 installed (never in the images; ``unsupported`` checks).

    Args:
        endpoint: The profile's endpoint.
        model: The model.
        settings: The model's settings (its thinking level).

    Returns:
        The pydantic-ai model.
    """
    profile = endpoint.profile
    bedrock = importlib.import_module("anthropic.lib.bedrock")
    client = bedrock.AsyncAnthropicBedrock(
        aws_region=profile.location,
        base_url=endpoint.base_url,
        http_client=endpoint.client,
        max_retries=profile.max_retries,
        timeout=profile.request_timeout,
    )
    provider = AnthropicProvider(anthropic_client=client)
    return AnthropicModel(model, provider=provider, settings=settings)
