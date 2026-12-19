"""Driven (secondary) ports of retrieval.

Each module holds the ports of one capability; import them from this package.

- ``_catalog``: what retrieval reads from the catalog.
- ``_indexes``: the stored chunks, the database's indexes and the external index backends.
- ``_ai``: provider profiles and roles, the model factory, embedding, reranking and single
  LLM steps.
- ``_agents``: the agentic explorer and the answering agent.
- ``_browsing``: the read tools those agents call.
- ``_caches``: the HyDE and agentic answer caches.
- ``_modes``: library modes, mode rules, searchers and the pipeline of a mode.
- ``_access``: library roles.
- ``_spending``: spend, prices and call rates.
- ``_tracing``: search tracing.
"""

from exactdocs.retrieval.ports.driven._access import AccessPolicy
from exactdocs.retrieval.ports.driven._agents import AgentReads, Answerer, AnswerProgress, Explorer
from exactdocs.retrieval.ports.driven._ai import (
    CandidateJudge,
    EmbeddingModels,
    Embeddings,
    HypotheticalAnswers,
    ModelFactory,
    ModelRoles,
    ProviderProfiles,
    Reranker,
    RoleThinkingLevels,
    SecretBox,
)
from exactdocs.retrieval.ports.driven._browsing import DocsBrowser, LibrariesBrowser
from exactdocs.retrieval.ports.driven._caches import AgentAnswerCache, HypotheticalAnswerCache
from exactdocs.retrieval.ports.driven._catalog import (
    ActiveManifests,
    ArticleSuggestions,
    ArticleTitles,
    DefaultVersions,
    InstructionFiles,
    Libraries,
    LibraryVersions,
    RenamedPaths,
    SearchableVersions,
    VersionArticles,
)
from exactdocs.retrieval.ports.driven._indexes import (
    ChunkRepository,
    IndexBackend,
    NativeHybrid,
    NativeRerank,
    SearchBackend,
    SearchIndex,
    SearchIndexMaintenance,
    StoredVectors,
    VectorBackend,
    VectorIndex,
)
from exactdocs.retrieval.ports.driven._modes import (
    LibraryModes,
    ModeSettings,
    RetrievalPipeline,
    Searchers,
)
from exactdocs.retrieval.ports.driven._spending import CallRates, Prices, SpendLedger
from exactdocs.retrieval.ports.driven._tracing import SearchSpan, SearchTracer

__all__ = [
    "AccessPolicy",
    "ActiveManifests",
    "AgentAnswerCache",
    "AgentReads",
    "AnswerProgress",
    "Answerer",
    "ArticleSuggestions",
    "ArticleTitles",
    "CallRates",
    "CandidateJudge",
    "ChunkRepository",
    "DefaultVersions",
    "DocsBrowser",
    "EmbeddingModels",
    "Embeddings",
    "Explorer",
    "HypotheticalAnswerCache",
    "HypotheticalAnswers",
    "IndexBackend",
    "InstructionFiles",
    "Libraries",
    "LibrariesBrowser",
    "LibraryModes",
    "LibraryVersions",
    "ModeSettings",
    "ModelFactory",
    "ModelRoles",
    "NativeHybrid",
    "NativeRerank",
    "Prices",
    "ProviderProfiles",
    "RenamedPaths",
    "Reranker",
    "RetrievalPipeline",
    "RoleThinkingLevels",
    "SearchBackend",
    "SearchIndex",
    "SearchIndexMaintenance",
    "SearchSpan",
    "SearchTracer",
    "SearchableVersions",
    "Searchers",
    "SecretBox",
    "SpendLedger",
    "StoredVectors",
    "VectorBackend",
    "VectorIndex",
    "VersionArticles",
]
