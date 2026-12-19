"""The retrieval modes: which one a search runs, under which rules, and how it is reranked."""

from exactdocs.retrieval.models import RerankLimits, RetrievalMode
from exactdocs.retrieval.module._inputs import ModelProviders, SearchPolicy
from exactdocs.retrieval.module._shared._ai import AiServices
from exactdocs.retrieval.module._shared._backends import Backends
from exactdocs.retrieval.ports.driven import RetrievalPipeline
from exactdocs.retrieval.use_cases import ModePolicy, NoModeSettings, Reranking, RetrievalModes


def retrieval_modes(
    *,
    policy: SearchPolicy,
    providers: ModelProviders,
    services: AiServices,
    backends: Backends,
    built: dict[RetrievalMode, RetrievalPipeline],
) -> RetrievalModes:
    """Put the pipelines behind the mode rules and the reranker.

    Args:
        policy: The library modes, mode rules, extra pipelines and reranking choices.
        providers: The role resolution that replaces the configured one (tests).
        services: The providers, the spend and the embedding runs.
        backends: The chunks and the vector store.
        built: The built-in pipeline of each mode that can run.

    Returns:
        The modes every search goes through.
    """
    configuration, chunks = services.providers, backends.chunks
    return RetrievalModes(
        policy=ModePolicy(
            settings=policy.mode_settings or NoModeSettings(),
            searchers=policy.searchers,
            configured=tuple(policy.mode_rules),
        ),
        pipelines={**built, **(policy.pipelines or {})},
        roles=providers.roles or configuration,
        library_modes=policy.library_modes,
        instance_mode=policy.instance_mode,
        vectors=backends.vectors,
        reranking=Reranking(
            providers=configuration,
            chunks=chunks,
            limits=policy.rerank_limits or RerankLimits(),
            judge=policy.judge,
            spend=services.spend,
        ),
        rerank_with=policy.rerank_with,
        embedded=services.runs,
        spend=services.spend,
        chunks=chunks,
        providers=configuration,
    )
