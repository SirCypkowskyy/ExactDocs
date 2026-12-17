"""Fill the records ``RetrievalModule.build`` takes, one function per record.

``ReadSide.build`` calls them, so the adapters behind each record are counted here, by the
function that names them, instead of all on the read side's builder.
"""

from collections.abc import Mapping

from sqlalchemy.ext.asyncio import AsyncEngine

from exactdocs.bootstrap._wire.ai_startup import agent_bounds, rerank_limits
from exactdocs.bootstrap._wire.catalog import ReadAccess
from exactdocs.bootstrap._wire.generation import Generation
from exactdocs.bootstrap.ai.models import AiEmbeddingModels, ConfiguredAi
from exactdocs.bootstrap.connections import CatalogForRetrieval
from exactdocs.bootstrap.indexes.backends import IndexBackends
from exactdocs.bootstrap.indexes.text import TextIndex
from exactdocs.bootstrap.secrets.ai_keys import AiKeys
from exactdocs.bootstrap.settings import Settings
from exactdocs.bootstrap.telemetry.setup import agent_reads as telemetry_agent_reads
from exactdocs.catalog import CatalogModule
from exactdocs.retrieval import (
    Agents,
    CatalogReads,
    IndexStores,
    ModelProviders,
    SearchPolicy,
    Spending,
)
from exactdocs.retrieval.adapters.driven.postgres_vectors import PostgresVectorIndex
from exactdocs.retrieval.adapters.driven.sqlite import (
    SqliteChunkRepository,
    SqliteLibraryModes,
    SqliteModeSettings,
    SqliteProviderProfiles,
    SqliteRoleThinkingLevels,
)
from exactdocs.retrieval.adapters.driven.sqlite_vectors import SqliteVectorIndex
from exactdocs.retrieval.models import RetrievalMode
from exactdocs.retrieval.ports.driven import (
    AgentReads,
    EmbeddingModels,
    ModelFactory,
    ModelRoles,
    RetrievalPipeline,
    Searchers,
)


def catalog_reads(catalog: CatalogModule) -> CatalogReads:
    """Connect retrieval's catalog ports to the catalog through the bridges.

    Args:
        catalog: The catalog domain.

    Returns:
        What retrieval reads from the catalog.
    """
    bridges = CatalogForRetrieval.of(catalog)
    return CatalogReads(
        searchable=bridges.searchable,
        libraries=bridges.libraries,
        defaults=bridges.defaults,
        manifests=bridges.manifests,
        renames=bridges.renames,
        suggestions=bridges.suggestions,
        known_versions=bridges.known_versions,
        article_titles=bridges.article_titles,
        version_articles=bridges.version_articles,
        instruction_files=bridges.instruction_files,
    )


def index_stores(
    engine: AsyncEngine,
    *,
    text: TextIndex,
    vectors: PostgresVectorIndex | SqliteVectorIndex,
    backends: IndexBackends,
) -> IndexStores:
    """Put the database's chunks and indexes beside the external backends.

    Args:
        engine: The database.
        text: The database's full-text index.
        vectors: The database's vector store, which also reads its vectors back.
        backends: The external search and vector backends (#352).

    Returns:
        The stores.
    """
    return IndexStores(
        chunks=SqliteChunkRepository(engine=engine),
        search=text.index,
        maintenance=text.index,
        vectors=vectors,
        stored_vectors=vectors,
        search_backend=backends.search,
        vector_backend=backends.vectors,
    )


def search_policy(
    engine: AsyncEngine,
    settings: Settings,
    *,
    access: ReadAccess,
    generation: Generation,
    searchers: Searchers | None,
    pipelines: Mapping[RetrievalMode, RetrievalPipeline] | None,
) -> SearchPolicy:
    """Read the stored and configured mode rules, roles and ranking choices.

    Args:
        engine: The database.
        settings: The runtime configuration.
        access: Shared library policy, or open access for the owner's read-only process.
        generation: The LLM judge.
        searchers: Resolves the caller for the mode rules in server mode.
        pipelines: Retrieval modes beside BM25 (tests).

    Returns:
        The policy.
    """
    return SearchPolicy(
        library_modes=SqliteLibraryModes(engine=engine),
        access=access,
        instance_mode=settings.ai.mode,
        mode_settings=SqliteModeSettings(engine=engine),
        searchers=searchers,
        mode_rules=settings.ai.mode_rules.rules(),
        pipelines=pipelines,
        rerank_limits=rerank_limits(settings),
        rerank_with=settings.ai.rerank_with,
        judge=generation.judge,
        query_docs_token_budget=settings.query_docs_token_budget,
    )


def model_providers(
    engine: AsyncEngine,
    settings: Settings,
    *,
    configured: ConfiguredAi,
    models: ModelFactory,
    keys: AiKeys,
    embeddings: EmbeddingModels | None,
    roles: ModelRoles | None,
) -> ModelProviders:
    """Gather the configured and stored providers, the model factory and the embedder.

    Args:
        engine: The database.
        settings: The runtime configuration.
        configured: The AI configuration of the environment and the configuration file.
        models: Builds the models.
        keys: Seals the keys of stored profiles.
        embeddings: Wraps the embedder instead of pydantic-ai (tests and the eval suite).
        roles: Stands in for the role resolution over the configured profiles (tests).

    Returns:
        The providers.
    """
    return ModelProviders(
        roles=roles,
        configured_profiles=configured.profiles,
        stored_profiles=SqliteProviderProfiles(engine=engine),
        thinking_levels=SqliteRoleThinkingLevels(engine=engine),
        instance_roles=configured.roles,
        models=models,
        secret_box=keys.provider_box,
        embedding_models=embeddings or AiEmbeddingModels(),
        embedding_dimensions=settings.ai.embedding.dimensions,
        embedding_batch_size=settings.ai.embedding.batch_size,
    )


def spending(generation: Generation, configured: ConfiguredAi) -> Spending:
    """Take the spend ledger and rates from the generation side, the limits from the settings.

    Args:
        generation: The spend ledger, prices and call rates.
        configured: The operator's prices and budgets.

    Returns:
        The spending.
    """
    return Spending(
        spend=generation.spend,
        prices=generation.prices,
        price_overrides=configured.prices,
        budgets=configured.budgets,
        call_rates=generation.call_rates,
    )


def agents(
    settings: Settings, *, generation: Generation, keys: AiKeys, reads: AgentReads | None
) -> Agents:
    """Give retrieval the LLM writers, their limits and their caches.

    Args:
        settings: The runtime configuration.
        generation: The explorer, the answerer, HyDE's writer and the caches.
        keys: The HMAC keys of the caches.
        reads: Records the agentic explorer's reads (the eval suite's trace check); by default
            span events when telemetry is on, else nothing.

    Returns:
        The agents.
    """
    return Agents(
        explorer=generation.explorer,
        answerer=generation.answerer,
        agent_bounds=agent_bounds(settings),
        agent_reads=reads or telemetry_agent_reads(settings),
        hypotheses=generation.hyde,
        hypothesis_cache=generation.hypotheses,
        hyde_cache_key=keys.hyde_cache_key,
        hyde_cache_ttl=settings.ai.hyde.cache_ttl,
        agent_answer_cache=generation.answers,
        agent_cache_key=keys.agent_cache_key,
        agent_cache_enabled=settings.ai.agentic_cache.enabled,
        agent_cache_threshold=settings.ai.agentic_cache.threshold,
        agent_cache_scope=settings.ai.agentic_cache.scope,
        agent_cache_ttl=settings.ai.agentic_cache.ttl,
    )
