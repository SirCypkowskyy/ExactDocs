"""The use cases that run and report the AI side: providers, embedding jobs and spend."""

from dataclasses import dataclass
from typing import Self

from exactdocs.retrieval.module._inputs import CatalogReads, SearchPolicy
from exactdocs.retrieval.module._shared import Foundation
from exactdocs.retrieval.ports.driving import (
    CountVersionChunks,
    EmbedBatch,
    EstimateEmbedding,
    FinishEmbedding,
    GetAiUsage,
    GetEmbeddingProgress,
    GetSpendHistory,
    ListUnembeddedVersions,
    OpenEmbeddingSpace,
    PlanEmbedding,
)
from exactdocs.retrieval.use_cases import (
    CountVersionChunksUseCase,
    EmbedBatchUseCase,
    EstimateEmbeddingUseCase,
    FinishEmbeddingUseCase,
    GetAiUsageUseCase,
    GetEmbeddingProgressUseCase,
    GetSpendHistoryUseCase,
    ListUnembeddedVersionsUseCase,
    OpenEmbeddingSpaceUseCase,
    PlanEmbeddingUseCase,
    ProviderAdministration,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class AiAdministration:
    """Providers, embedding jobs and spend, the ports of ``RetrievalModule`` with the same names."""

    administration: ProviderAdministration
    """List, get, save, delete and check AI providers. List and check roles. Set thinking levels."""
    open_embedding_space: OpenEmbeddingSpace
    """Finds the embedding space of a model, or creates one when the model changed."""
    plan_embedding: PlanEmbedding
    """Starts an ``embed`` job of one version: its space and how much is missing."""
    embed_batch: EmbedBatch
    """Embeds the next batch of a version's chunks (one durable step of the job)."""
    finish_embedding: FinishEmbedding
    """Switches spaces once the configured model's covers every version."""
    list_unembedded_versions: ListUnembeddedVersions
    """The versions to queue ``embed`` jobs for."""
    estimate_embedding: EstimateEmbedding
    """Chunks, tokens and US dollars of embedding what is not embedded yet."""
    get_embedding_progress: GetEmbeddingProgress
    """How far each embedding space has got (``GET /api/v1/ai/embedding``)."""
    count_version_chunks: CountVersionChunks
    """Chunks and embedded chunks of a page of versions, for the catalog's version list."""
    get_ai_usage: GetAiUsage
    """Spend and budget left per scope (``GET /api/v1/ai/usage``)."""
    get_spend_history: GetSpendHistory
    """One scope's spend per UTC day or month (``GET /api/v1/ai/usage/history``)."""

    @classmethod
    def build(cls, *, catalog: CatalogReads, policy: SearchPolicy, shared: Foundation) -> Self:
        """Build the AI side's administration over the shared providers, runs and spend.

        Args:
            catalog: The versions an embedding job plans.
            policy: Library roles.
            shared: The providers, the embedding runs, the spend and the vector store.

        Returns:
            The use cases.
        """
        runs, spend = shared.services.runs, shared.services.spend
        return cls(
            administration=ProviderAdministration.over(shared.services.providers),
            open_embedding_space=OpenEmbeddingSpaceUseCase(
                vectors=shared.backends.vectors, clock=shared.clock
            ),
            plan_embedding=PlanEmbeddingUseCase(runs=runs, versions=catalog.searchable),
            embed_batch=EmbedBatchUseCase(runs=runs),
            finish_embedding=FinishEmbeddingUseCase(runs=runs),
            list_unembedded_versions=ListUnembeddedVersionsUseCase(runs=runs),
            estimate_embedding=EstimateEmbeddingUseCase(runs=runs),
            get_embedding_progress=GetEmbeddingProgressUseCase(runs=runs),
            count_version_chunks=CountVersionChunksUseCase(runs=runs, access=policy.access),
            get_ai_usage=GetAiUsageUseCase(spend=spend),
            get_spend_history=GetSpendHistoryUseCase(spend=spend),
        )
