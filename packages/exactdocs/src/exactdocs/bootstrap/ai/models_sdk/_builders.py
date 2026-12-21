"""The chat, embedding and reranking models of an endpoint, instrumented for OpenTelemetry."""

import importlib
import logging
from collections.abc import Callable

from pydantic_ai import Embedder
from pydantic_ai.embeddings.google import GoogleEmbeddingModel
from pydantic_ai.models import Model
from pydantic_ai.models.anthropic import AnthropicModel
from pydantic_ai.models.cerebras import CerebrasModel, CerebrasModelSettings
from pydantic_ai.models.google import GoogleModel
from pydantic_ai.models.instrumented import InstrumentationSettings, instrument_model
from pydantic_ai.models.ollama import OllamaModel
from pydantic_ai.models.openai import OpenAIChatModel, OpenAIResponsesModel
from pydantic_ai.models.openrouter import OpenRouterModel
from pydantic_ai.models.system_one import SystemOneModel
from pydantic_ai.providers.anthropic import AnthropicProvider
from pydantic_ai.providers.system_one import SystemOneProvider
from pydantic_ai.settings import ModelSettings

from exactdocs.bootstrap.ai.constants import NO_KEY, RERANK_DIALECTS
from exactdocs.bootstrap.ai.endpoint import Endpoint
from exactdocs.bootstrap.ai.models_sdk._providers import (
    anthropic_client,
    bedrock_model,
    google_provider,
    openai_provider,
)
from exactdocs.bootstrap.ai.models_sdk._thinking import thinking_room, thinking_settings
from exactdocs.bootstrap.ai.models_sdk._thinking_room import ThinkingRoom
from exactdocs.retrieval.adapters.driven.http_reranker import HttpReranker, RerankDialect
from exactdocs.retrieval.errors import ProviderUnsupportedError
from exactdocs.retrieval.models import AnthropicPlatform, ProviderKind, ThinkingLevel
from exactdocs.retrieval.ports.driven import Reranker

logger = logging.getLogger(__name__)


def instrumentation() -> InstrumentationSettings:
    """Instrument model and embedding calls without their content (decision record, *Telemetry*).

    Spans and the ``gen_ai.client.token.usage`` and ``operation.cost`` metrics go to the global
    providers ``telemetry.otel`` sets up; their labels are the provider, the model, the operation
    and the token type, never a library, a user or the query. No prompt or completion is recorded.

    Returns:
        The settings.
    """
    return InstrumentationSettings(include_content=False)


async def chat_model(endpoint: Endpoint, model: str, thinking: ThinkingLevel | None) -> Model:
    """Build the chat model of the profile's kind with its thinking level, instrumented.

    The level becomes the model's own setting (``thinking_settings``), so every call made with
    it sends the provider's control for the level: HyDE, the judge, the agentic mode and
    ``exactdocs ai check`` alike. A model that cannot take one gets none (``list_roles`` and the
    start say so). Calls are instrumented without content (*Telemetry*).

    Args:
        endpoint: The profile's endpoint.
        model: The model (an Azure deployment for ``azure``).
        thinking: The role's level; ``None``: the provider's default.

    Returns:
        The pydantic-ai model.
    """
    build = await _chat_builder(endpoint, model)
    built = build(None)
    if thinking is not None:
        settings = thinking_settings(endpoint.profile.kind, built, thinking)
        if settings is None:
            logger.debug(
                "AI model %s:%s takes no thinking level: %s is left out",
                endpoint.profile.name,
                model,
                thinking.value,
            )
        else:
            built = build(settings)
            if (room := thinking_room(built, thinking)) > 0:
                built = ThinkingRoom(built, room=room)
    return instrument_model(built, instrumentation())


async def bare_chat_model(endpoint: Endpoint, model: str) -> Model:
    """Build the chat model of the profile's kind without settings or instrumentation.

    Args:
        endpoint: The profile's endpoint.
        model: The model.

    Returns:
        The pydantic-ai model, for its profile (nothing is called).
    """
    return (await _chat_builder(endpoint, model))(None)


async def _chat_builder(endpoint: Endpoint, model: str) -> Callable[[ModelSettings | None], Model]:
    """Prepare the chat model of the profile's kind (decision record, *Provider abstraction*).

    The provider (its client, its credentials) is made once; the model is then built with or
    without settings, which need the model's profile to be chosen.

    Args:
        endpoint: The profile's endpoint.
        model: The model (an Azure deployment for ``azure``).

    Returns:
        Builds the pydantic-ai model with the settings given.

    Raises:
        ProviderUnsupportedError: The profile's kind serves no chat model.
    """
    profile = endpoint.profile
    if not profile.kind.has_chat:
        reason = f"kind {profile.kind.value} serves a reranker only, not a chat model"
        raise ProviderUnsupportedError(profile.name, reason)
    match profile.kind:
        case ProviderKind.ANTHROPIC if profile.anthropic_platform is AnthropicPlatform.BEDROCK:
            return lambda settings: bedrock_model(endpoint, model, settings)
        case ProviderKind.ANTHROPIC:
            claude = AnthropicProvider(anthropic_client=await anthropic_client(endpoint))
            return lambda settings: AnthropicModel(model, provider=claude, settings=settings)
        case ProviderKind.GOOGLE | ProviderKind.GOOGLE_VERTEX:
            google = await google_provider(endpoint)
            return lambda settings: GoogleModel(model, provider=google, settings=settings)
        case ProviderKind.SYSTEM_ONE:
            # The URL and the key are always given: never SYSTEM_ONE_BASE_URL or _API_KEY.
            system_one = SystemOneProvider(
                base_url=endpoint.base_url,
                api_key=endpoint.key or NO_KEY,
                http_client=endpoint.client,
            )
            return lambda settings: SystemOneModel(model, provider=system_one, settings=settings)
        case ProviderKind.CEREBRAS:
            cerebras = openai_provider(endpoint)
            return lambda settings: CerebrasModel(
                model,
                provider=cerebras,
                settings=None if settings is None else CerebrasModelSettings(**settings),
            )
        case _:
            model_class = {
                ProviderKind.OPENAI: OpenAIResponsesModel,
                ProviderKind.OPENROUTER: OpenRouterModel,
                ProviderKind.OLLAMA: OllamaModel,
            }.get(profile.kind, OpenAIChatModel)
            openai = openai_provider(endpoint)
            return lambda settings: model_class(model, provider=openai, settings=settings)


async def embedder(endpoint: Endpoint, model: str) -> Embedder:
    """Build the embedder of the profile's kind.

    Args:
        endpoint: The profile's endpoint.
        model: The embedding model.

    Returns:
        The pydantic-ai embedder.

    Raises:
        ProviderUnsupportedError: The kind has no embedding API (Anthropic, TEI).
    """
    profile = endpoint.profile
    if not profile.kind.has_embeddings:
        raise ProviderUnsupportedError(profile.name, f"kind {profile.kind.value} has no embeddings")
    if profile.kind in {ProviderKind.GOOGLE, ProviderKind.GOOGLE_VERTEX}:
        return Embedder(
            GoogleEmbeddingModel(model, provider=await google_provider(endpoint)),
            instrument=instrumentation(),
        )
    # Imported here: pydantic-ai's OpenAI embeddings module imports tiktoken at load. Only an
    # OpenAI-API embedding role loads it, and nothing ever calls it (no `count_tokens`), so no
    # encoding is ever fetched from openaipublic.blob.core.windows.net.
    openai_embeddings = importlib.import_module("pydantic_ai.embeddings.openai")
    return Embedder(
        openai_embeddings.OpenAIEmbeddingModel(model, provider=openai_provider(endpoint)),
        instrument=instrumentation(),
    )


def reranker(endpoint: Endpoint, model: str) -> Reranker:
    """Build the HTTP reranker of a profile: Cohere-compatible ``/rerank``, or TEI's.

    Cohere, Jina, Voyage and Azure AI Foundry are ``openai-compatible`` profiles whose base URL
    carries the version prefix (``https://api.cohere.com/v2``); vLLM and LiteLLM speak the same
    dialect; a ``tei`` profile speaks TEI's.

    Args:
        endpoint: The profile's endpoint.
        model: The rerank model.

    Returns:
        The reranker, on the profile's one HTTP client.

    Raises:
        ProviderUnsupportedError: The kind has no rerank API.
    """
    profile = endpoint.profile
    dialect = RERANK_DIALECTS.get(profile.kind.value)
    if dialect is None:
        reason = (
            f"kind {profile.kind.value} has no rerank API; use an openai-compatible (Cohere, "
            "Jina, Voyage, Azure AI Foundry), vllm, litellm or tei profile (the LLM judge "
            "reranks with any chat model)"
        )
        raise ProviderUnsupportedError(profile.name, reason)
    return HttpReranker(
        client=endpoint.client,
        base_url=endpoint.base_url,
        model=model,
        key=endpoint.key,
        dialect=RerankDialect(dialect),
    )
