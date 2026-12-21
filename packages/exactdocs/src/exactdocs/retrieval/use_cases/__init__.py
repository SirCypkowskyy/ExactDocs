"""Retrieval use cases available to the composition root.

``article_groups``, ``embedding_text`` and ``text_budget`` have no production reader outside
this package. They are exported for ``packages/exactdocs/evals``, which may not import a
private module.
"""

from exactdocs.retrieval.use_cases._administration import ProviderAdministration
from exactdocs.retrieval.use_cases._answering import LibrariesScope, VersionBrowser
from exactdocs.retrieval.use_cases._caches import (
    AgentAnswerCaching,
    NoAgentAnswerCache,
    NoHypothesisCache,
    PruneHypothesesUseCase,
)
from exactdocs.retrieval.use_cases._embedding import (
    CountVersionChunksUseCase,
    EmbedBatchUseCase,
    EmbeddingRuns,
    EstimateEmbeddingUseCase,
    FinishEmbeddingUseCase,
    GetEmbeddingProgressUseCase,
    ListUnembeddedVersionsUseCase,
    OpenEmbeddingSpaceUseCase,
    PlanEmbeddingUseCase,
    embedding_text,
)
from exactdocs.retrieval.use_cases._external import (
    CheckExternalIndexesUseCase,
    ExternalIndexes,
    ExternalSearchIndex,
    ExternalVectorIndex,
    RebuildExternalIndexesUseCase,
)
from exactdocs.retrieval.use_cases._mode_administration import (
    ForgetLibraryUseCase,
    GetAccountRetrievalUseCase,
    GetLibraryRetrievalUseCase,
    GetVectorStoreStateUseCase,
    ListModeRulesUseCase,
    ListModesUseCase,
    RemoveModeRuleUseCase,
    SaveModeRuleUseCase,
    SetAccountRetrievalUseCase,
    SetLibraryRetrievalUseCase,
)
from exactdocs.retrieval.use_cases._modes import ModePolicy, NoModeSettings
from exactdocs.retrieval.use_cases._pipelines import (
    AgenticPipeline,
    Bm25Pipeline,
    HybridPipeline,
    HydePipeline,
    VectorPipeline,
)
from exactdocs.retrieval.use_cases._providers import (
    AiProviders,
    CheckProviderUseCase,
    CheckRolesUseCase,
    DeleteProviderUseCase,
    GetProviderUseCase,
    ListProvidersUseCase,
    ListRolesUseCase,
    NoModelFactory,
    NoModelRoles,
    NoStoredProfiles,
    NoStoredThinking,
    SaveProviderUseCase,
    SetRoleThinkingUseCase,
    provider_configuration,
)
from exactdocs.retrieval.use_cases._reranking import Reranking
from exactdocs.retrieval.use_cases._resolution import (
    ResolveLibraryIdUseCase,
    ResolveLibraryNameUseCase,
)
from exactdocs.retrieval.use_cases._response_size import section_cost, text_budget
from exactdocs.retrieval.use_cases._results import article_groups
from exactdocs.retrieval.use_cases._search import (
    AnswerQuestionUseCase,
    GetAnswerAvailabilityUseCase,
    RetrievalModes,
    SearchAllLibrariesUseCase,
)
from exactdocs.retrieval.use_cases._searching import (
    ArticleOutlineUseCase,
    QueryDocsUseCase,
    ReadChunkUseCase,
    SearchDocsTextUseCase,
    SearchDocsUseCase,
)
from exactdocs.retrieval.use_cases._spending import (
    AiSpend,
    GetAiUsageUseCase,
    GetSpendHistoryUseCase,
    NoSpendLedger,
    PriceBook,
)
from exactdocs.retrieval.use_cases._tracing import UnrecordedAgentReads, UntracedSearches
from exactdocs.retrieval.use_cases._upkeep import (
    CollectChunksUseCase,
    DiscardPendingChunksUseCase,
    GetChunkSetsUseCase,
    GetSearchIndexStateUseCase,
    IndexManifestUseCase,
    RebuildSearchIndexUseCase,
    RemoveChunksUseCase,
    RetagArticlesUseCase,
)

__all__ = [
    "AgentAnswerCaching",
    "AgenticPipeline",
    "AiProviders",
    "AiSpend",
    "AnswerQuestionUseCase",
    "ArticleOutlineUseCase",
    "Bm25Pipeline",
    "CheckExternalIndexesUseCase",
    "CheckProviderUseCase",
    "CheckRolesUseCase",
    "CollectChunksUseCase",
    "CountVersionChunksUseCase",
    "DeleteProviderUseCase",
    "DiscardPendingChunksUseCase",
    "EmbedBatchUseCase",
    "EmbeddingRuns",
    "EstimateEmbeddingUseCase",
    "ExternalIndexes",
    "ExternalSearchIndex",
    "ExternalVectorIndex",
    "FinishEmbeddingUseCase",
    "ForgetLibraryUseCase",
    "GetAccountRetrievalUseCase",
    "GetAiUsageUseCase",
    "GetAnswerAvailabilityUseCase",
    "GetChunkSetsUseCase",
    "GetEmbeddingProgressUseCase",
    "GetLibraryRetrievalUseCase",
    "GetProviderUseCase",
    "GetSearchIndexStateUseCase",
    "GetSpendHistoryUseCase",
    "GetVectorStoreStateUseCase",
    "HybridPipeline",
    "HydePipeline",
    "IndexManifestUseCase",
    "LibrariesScope",
    "ListModeRulesUseCase",
    "ListModesUseCase",
    "ListProvidersUseCase",
    "ListRolesUseCase",
    "ListUnembeddedVersionsUseCase",
    "ModePolicy",
    "NoAgentAnswerCache",
    "NoHypothesisCache",
    "NoModeSettings",
    "NoModelFactory",
    "NoModelRoles",
    "NoSpendLedger",
    "NoStoredProfiles",
    "NoStoredThinking",
    "OpenEmbeddingSpaceUseCase",
    "PlanEmbeddingUseCase",
    "PriceBook",
    "ProviderAdministration",
    "PruneHypothesesUseCase",
    "QueryDocsUseCase",
    "ReadChunkUseCase",
    "RebuildExternalIndexesUseCase",
    "RebuildSearchIndexUseCase",
    "RemoveChunksUseCase",
    "RemoveModeRuleUseCase",
    "Reranking",
    "ResolveLibraryIdUseCase",
    "ResolveLibraryNameUseCase",
    "RetagArticlesUseCase",
    "RetrievalModes",
    "SaveModeRuleUseCase",
    "SaveProviderUseCase",
    "SearchAllLibrariesUseCase",
    "SearchDocsTextUseCase",
    "SearchDocsUseCase",
    "SetAccountRetrievalUseCase",
    "SetLibraryRetrievalUseCase",
    "SetRoleThinkingUseCase",
    "UnrecordedAgentReads",
    "UntracedSearches",
    "VectorPipeline",
    "VersionBrowser",
    "article_groups",
    "embedding_text",
    "provider_configuration",
    "section_cost",
    "text_budget",
]
