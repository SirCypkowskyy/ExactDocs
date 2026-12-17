"""The built-in pipeline of each retrieval mode the adapters given can run."""

from exactdocs.retrieval.models import AgentBounds, RetrievalMode
from exactdocs.retrieval.module._inputs import Agents, CatalogReads, ModelProviders
from exactdocs.retrieval.module._shared._ai import AiServices
from exactdocs.retrieval.module._shared._backends import Backends
from exactdocs.retrieval.module._shared._caches import Caches
from exactdocs.retrieval.ports.driven import RetrievalPipeline, SearchTracer
from exactdocs.retrieval.use_cases import (
    AgenticPipeline,
    Bm25Pipeline,
    HybridPipeline,
    HydePipeline,
    NoHypothesisCache,
    UnrecordedAgentReads,
    VectorPipeline,
)


def built_pipelines(
    *,
    backends: Backends,
    services: AiServices,
    caches: Caches,
    agents: Agents,
    catalog: CatalogReads,
    providers: ModelProviders,
    tracer: SearchTracer,
) -> dict[RetrievalMode, RetrievalPipeline]:
    """Build ``bm25``, the vector modes with a vector store, HyDE and ``agentic`` with their agent.

    Args:
        backends: The indexes, chunks and vector store.
        services: The providers, the spend and the embedding runs.
        caches: HyDE's cache and the agentic answer cache.
        agents: The explorer, HyDE's writer and their settings.
        catalog: The articles and instruction files the explorer reads.
        providers: How long a query's embedding may take.
        tracer: Observes every search and its stages.

    Returns:
        The pipeline of each mode that can run.
    """
    search, vectors, chunks = backends.search, backends.vectors, backends.chunks
    built: dict[RetrievalMode, RetrievalPipeline] = {
        RetrievalMode.BM25: Bm25Pipeline(search=search)
    }
    if vectors is not None:
        hybrid = HybridPipeline(
            search=search,
            vectors=vectors,
            chunks=chunks,
            runs=services.runs,
            tracer=tracer,
            timeout=providers.query_embedding_timeout,
            native=backends.native,
            reranks=backends.reranks,
        )
        built[RetrievalMode.HYBRID] = hybrid
        built[RetrievalMode.VECTOR] = VectorPipeline(hybrid=hybrid)
        if agents.hypotheses is not None:
            built[RetrievalMode.HYBRID_HYDE] = HydePipeline(
                hybrid=hybrid,
                providers=services.providers,
                writer=agents.hypotheses,
                cache=caches.prune.hypotheses
                if agents.hyde_cache_key is not None
                else NoHypothesisCache(),
                cache_key=agents.hyde_cache_key or b"",
                spend=services.spend,
                tracer=tracer,
                timeout=agents.hyde_timeout,
            )
    if agents.explorer is not None:
        built[RetrievalMode.AGENTIC] = AgenticPipeline(
            providers=services.providers,
            chunks=chunks,
            search=search,
            spend=services.spend,
            explorer=agents.explorer,
            articles=catalog.version_articles,
            bounds=agents.agent_bounds or AgentBounds(),
            tracer=tracer,
            instructions=catalog.instruction_files,
            reads=agents.agent_reads or UnrecordedAgentReads(),
            cache=caches.caching,
        )
    return built
