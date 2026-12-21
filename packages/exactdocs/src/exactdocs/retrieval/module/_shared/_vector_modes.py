"""The pipelines of the modes that search vectors: ``hybrid``, ``vector`` and HyDE."""

from exactdocs.retrieval.models import RetrievalMode
from exactdocs.retrieval.module._inputs import Agents, ModelProviders
from exactdocs.retrieval.module._shared._ai import AiServices
from exactdocs.retrieval.module._shared._backends import Backends
from exactdocs.retrieval.module._shared._caches import Caches
from exactdocs.retrieval.ports.driven import RetrievalPipeline, SearchTracer
from exactdocs.retrieval.use_cases import (
    HybridPipeline,
    HydePipeline,
    NoHypothesisCache,
    VectorPipeline,
)


def vector_pipelines(
    *,
    backends: Backends,
    services: AiServices,
    caches: Caches,
    agents: Agents,
    providers: ModelProviders,
    tracer: SearchTracer,
) -> dict[RetrievalMode, RetrievalPipeline]:
    """Build ``hybrid`` and ``vector`` with a vector store, and HyDE with its writer too.

    Args:
        backends: The indexes, chunks and vector store.
        services: The providers, the spend and the embedding runs.
        caches: HyDE's cache.
        agents: HyDE's writer and its settings.
        providers: How long a query's embedding may take.
        tracer: Observes every search and its stages.

    Returns:
        The pipeline of each of these modes that can run; none without a vector store.
    """
    search, vectors, chunks = backends.search, backends.vectors, backends.chunks
    built: dict[RetrievalMode, RetrievalPipeline] = {}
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
    return built
