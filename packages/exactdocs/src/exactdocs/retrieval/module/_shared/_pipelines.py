"""The built-in pipeline of each retrieval mode the adapters given can run."""

from exactdocs.retrieval.models import RetrievalMode
from exactdocs.retrieval.module._inputs import Agents, CatalogReads, ModelProviders
from exactdocs.retrieval.module._shared._agentic import agentic_pipeline
from exactdocs.retrieval.module._shared._ai import AiServices
from exactdocs.retrieval.module._shared._backends import Backends
from exactdocs.retrieval.module._shared._caches import Caches
from exactdocs.retrieval.module._shared._vector_modes import vector_pipelines
from exactdocs.retrieval.ports.driven import RetrievalPipeline, SearchTracer
from exactdocs.retrieval.use_cases import Bm25Pipeline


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
    built: dict[RetrievalMode, RetrievalPipeline] = {
        RetrievalMode.BM25: Bm25Pipeline(search=backends.search),
        **vector_pipelines(
            backends=backends,
            services=services,
            caches=caches,
            agents=agents,
            providers=providers,
            tracer=tracer,
        ),
    }
    agentic = agentic_pipeline(
        backends=backends,
        services=services,
        caches=caches,
        agents=agents,
        catalog=catalog,
        tracer=tracer,
    )
    if agentic is not None:
        built[RetrievalMode.AGENTIC] = agentic
    return built
