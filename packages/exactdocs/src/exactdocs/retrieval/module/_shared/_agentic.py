"""The ``agentic`` pipeline: the explorer, what it reads and its answer cache."""

from exactdocs.retrieval.models import AgentBounds
from exactdocs.retrieval.module._inputs import Agents, CatalogReads
from exactdocs.retrieval.module._shared._ai import AiServices
from exactdocs.retrieval.module._shared._backends import Backends
from exactdocs.retrieval.module._shared._caches import Caches
from exactdocs.retrieval.ports.driven import SearchTracer
from exactdocs.retrieval.use_cases import AgenticPipeline, UnrecordedAgentReads


def agentic_pipeline(
    *,
    backends: Backends,
    services: AiServices,
    caches: Caches,
    agents: Agents,
    catalog: CatalogReads,
    tracer: SearchTracer,
) -> AgenticPipeline | None:
    """Build ``agentic`` when an explorer is given.

    Args:
        backends: The index and chunks the explorer reads.
        services: The providers and the spend.
        caches: The agentic answer cache.
        agents: The explorer and its settings.
        catalog: The articles and instruction files the explorer reads.
        tracer: Observes every search and its stages.

    Returns:
        The pipeline, or ``None`` without an explorer.
    """
    if agents.explorer is None:
        return None
    return AgenticPipeline(
        providers=services.providers,
        chunks=backends.chunks,
        search=backends.search,
        spend=services.spend,
        explorer=agents.explorer,
        articles=catalog.version_articles,
        bounds=agents.agent_bounds or AgentBounds(),
        tracer=tracer,
        instructions=catalog.instruction_files,
        reads=agents.agent_reads or UnrecordedAgentReads(),
        cache=caches.caching,
    )
