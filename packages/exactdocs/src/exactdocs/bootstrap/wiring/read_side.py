"""Build the catalog and retrieval modules shared by the server and read-only MCP tools."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Self

from sqlalchemy.ext.asyncio import AsyncEngine

from exactdocs.bootstrap.ai.local import LocalModels
from exactdocs.bootstrap.ai.models import AiEmbeddingModels
from exactdocs.bootstrap.ai.startup import (
    LocalRoles,
    ai_configuration,
    local_roles,
    rerank_limits,
)
from exactdocs.bootstrap.connections import CatalogForRetrieval
from exactdocs.bootstrap.indexes.backends import IndexBackends, build_index_backends
from exactdocs.bootstrap.indexes.search_engine import PostgresSearchChoice
from exactdocs.bootstrap.indexes.selection import search_index, vector_index
from exactdocs.bootstrap.secrets.ai_keys import AiKeys
from exactdocs.bootstrap.settings import Settings
from exactdocs.bootstrap.telemetry.setup import agent_reads as telemetry_agent_reads
from exactdocs.bootstrap.telemetry.setup import search_tracer
from exactdocs.bootstrap.wiring.catalog import ReadAccess, build_catalog
from exactdocs.bootstrap.wiring.generation import Generation
from exactdocs.catalog import CatalogModule
from exactdocs.retrieval import RetrievalModule
from exactdocs.retrieval.adapters.driven.sqlite import (
    SqliteChunkRepository,
    SqliteLibraryModes,
    SqliteModeSettings,
    SqliteProviderProfiles,
    SqliteRoleThinkingLevels,
)
from exactdocs.retrieval.models import AgentBounds, RetrievalMode
from exactdocs.retrieval.ports.driven import (
    AgentReads,
    EmbeddingModels,
    ModelFactory,
    ModelRoles,
    RetrievalPipeline,
    Searchers,
)
from exactdocs_kernel import Clock


@dataclass(frozen=True, slots=True, kw_only=True)
class ReadSide:
    """The modules the read-only MCP tools use, and on PostgreSQL the search engine to choose."""

    catalog: CatalogModule
    """The catalog."""
    retrieval: RetrievalModule
    """Retrieval."""
    search_choice: PostgresSearchChoice | None
    """On PostgreSQL: the search engine, chosen once the schema is migrated."""
    local: LocalModels
    """Runs the ``local`` profiles' models."""
    local_roles: LocalRoles
    """The instance roles on local profiles, loaded at start."""
    index_backends: IndexBackends
    """The external search and vector backends (#352), not opened yet."""

    @classmethod
    def build(
        cls,
        engine: AsyncEngine,
        settings: Settings,
        *,
        access: ReadAccess,
        searchers: Searchers | None = None,
        model_roles: ModelRoles | None = None,
        pipelines: Mapping[RetrievalMode, RetrievalPipeline] | None = None,
        vector_extension: Callable[[], str] | None = None,
        model_factory: ModelFactory | None = None,
        embedding_models: EmbeddingModels | None = None,
        read_only: bool = False,
        spend_engine: AsyncEngine | None = None,
        clock: Clock | None = None,
        agent_reads: AgentReads | None = None,
        index_backends: IndexBackends | None = None,
    ) -> Self:
        """Build the catalog and retrieval modules: everything the read-only MCP tools use.

        Args:
            engine: The database.
            settings: The runtime configuration.
            access: Shared library policy, or open access for the owner's read-only process.
            searchers: Resolves the caller for retrieval mode rules in server mode.
            model_roles: Stands in for the role resolution over the configured profiles (tests).
            pipelines: Retrieval modes beside BM25 (tests, until the AI modes are built).
            vector_extension: Finds sqlite-vec's loadable extension (tests: one that cannot load).
            model_factory: Builds the models instead of pydantic-ai (tests and the eval suite).
            embedding_models: Wraps the embedder instead of pydantic-ai (tests and the eval suite:
                an in-process embedding, so no provider is called).
            read_only: The database is opened read-only (``serve --stdio``): spend is read from it,
                written over ``spend_engine``, and kept in memory when that fails.
            spend_engine: With ``read_only``, the one engine that may write: the spend ledger's.
            clock: Decides the spend windows (tests); the system clock by default.
            agent_reads: Records the agentic explorer's reads (the eval suite's trace check); by
                default span events when telemetry is on, else nothing.
            index_backends: The external search and vector backends (#352); by default those the
                settings name.

        Returns:
            The two modules (``StartupError`` when the AI configuration is invalid, or a backend
            is unknown, its extra missing or its options invalid), on PostgreSQL the search engine
            to choose at start, and the external backends.
        """
        keys = AiKeys.open(settings, read_only=read_only)
        backends = index_backends or build_index_backends(settings)
        runtime = ai_configuration(settings, model_factory)
        ai = runtime.configured
        catalog = build_catalog(engine, access)
        text = search_index(engine)
        vectors = vector_index(engine, sqlite_extension=vector_extension)
        generation = Generation.build(engine, read_only=read_only, spend_engine=spend_engine)
        from_catalog = CatalogForRetrieval.of(catalog)
        models = model_factory or runtime.model_factory(settings, keys.provider_box)
        embeddings = embedding_models or AiEmbeddingModels()
        retrieval = RetrievalModule.build(
            searchable=from_catalog.searchable,
            libraries=from_catalog.libraries,
            defaults=from_catalog.defaults,
            manifests=from_catalog.manifests,
            chunks=SqliteChunkRepository(engine=engine),
            search=text.index,
            maintenance=text.index,
            renames=from_catalog.renames,
            library_modes=SqliteLibraryModes(engine=engine),
            roles=model_roles,
            configured_profiles=ai.profiles,
            stored_profiles=SqliteProviderProfiles(engine=engine),
            thinking_levels=SqliteRoleThinkingLevels(engine=engine),
            instance_roles=ai.roles,
            models=models,
            secret_box=keys.provider_box,
            instance_mode=settings.ai.mode,
            rerank_limits=rerank_limits(settings),
            rerank_with=settings.ai.rerank_with,
            judge=generation.judge,
            pipelines=pipelines,
            suggestions=from_catalog.suggestions,
            known_versions=from_catalog.known_versions,
            query_docs_token_budget=settings.query_docs_token_budget,
            tracer=search_tracer(settings),
            vectors=vectors,
            embedding_models=embeddings,
            article_titles=from_catalog.article_titles,
            spend=generation.spend,
            prices=generation.prices,
            price_overrides=ai.prices,
            budgets=ai.budgets,
            call_rates=generation.call_rates,
            clock=clock,
            embedding_dimensions=settings.ai.embedding.dimensions,
            embedding_batch_size=settings.ai.embedding.batch_size,
            explorer=generation.explorer,
            answerer=generation.answerer,
            version_articles=from_catalog.version_articles,
            agent_bounds=AgentBounds(**settings.ai.agentic.model_dump()),
            agent_reads=agent_reads or telemetry_agent_reads(settings),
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
            instruction_files=from_catalog.instruction_files,
            access=access,
            mode_settings=SqliteModeSettings(engine=engine),
            searchers=searchers,
            mode_rules=settings.ai.mode_rules.rules(),
            search_backend=backends.search,
            vector_backend=backends.vectors,
            stored_vectors=vectors,
        )
        return cls(
            catalog=catalog,
            retrieval=retrieval,
            search_choice=text.choice,
            local=runtime.local,
            local_roles=local_roles(ai),
            index_backends=backends,
        )
