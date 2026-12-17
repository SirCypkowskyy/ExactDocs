"""``RetrievalModule``: retrieval's driving ports, and the build that wires them."""

from dataclasses import dataclass
from typing import Self

from exactdocs.retrieval.module._ai_administration import AiAdministration
from exactdocs.retrieval.module._answering import Answers
from exactdocs.retrieval.module._inputs import (
    Agents,
    CatalogReads,
    IndexStores,
    ModelProviders,
    SearchPolicy,
    Spending,
)
from exactdocs.retrieval.module._mode_administration import ModeAdministration
from exactdocs.retrieval.module._searching import Searches
from exactdocs.retrieval.module._shared import Foundation
from exactdocs.retrieval.module._upkeep import ChunkUpkeep
from exactdocs.retrieval.ports.driven import SearchTracer
from exactdocs.retrieval.ports.driving import (
    AnswerQuestion,
    ArticleOutline,
    CheckExternalIndexes,
    CollectChunks,
    CountVersionChunks,
    DiscardPendingChunks,
    EmbedBatch,
    EstimateEmbedding,
    FinishEmbedding,
    ForgetLibrary,
    GetAccountRetrieval,
    GetAiUsage,
    GetAnswerAvailability,
    GetChunkSets,
    GetEmbeddingProgress,
    GetLibraryRetrieval,
    GetSearchIndexState,
    GetSpendHistory,
    GetVectorStoreState,
    IndexManifest,
    ListModeRules,
    ListModes,
    ListUnembeddedVersions,
    OpenEmbeddingSpace,
    PlanEmbedding,
    PruneHypotheses,
    QueryDocs,
    ReadChunk,
    RebuildExternalIndexes,
    RebuildSearchIndex,
    RemoveChunks,
    RemoveModeRule,
    ResolveLibraryId,
    ResolveLibraryName,
    RetagArticles,
    SaveModeRule,
    SearchAllLibraries,
    SearchDocs,
    SearchDocsText,
    SetAccountRetrieval,
    SetLibraryRetrieval,
)
from exactdocs.retrieval.use_cases import ProviderAdministration
from exactdocs_kernel import Clock


@dataclass(frozen=True, slots=True, kw_only=True)
class RetrievalModule:
    """Retrieval's driving ports, ready to be exposed by driving adapters."""

    search_docs: SearchDocs
    """Searches one exact library version (``search_docs``)."""
    search_docs_text: SearchDocsText
    """The same search, for ``search_docs``' text: its chunks and budget (#748)."""
    search_all_libraries: SearchAllLibraries
    """Searches the default version of every library (``search_all_docs``)."""
    index_manifest: IndexManifest
    """Stores the chunks of a manifest ingestion made."""
    get_chunk_sets: GetChunkSets
    """The stored chunk sets of blobs, so ingestion does not chunk them again."""
    read_chunk: ReadChunk
    """One chunk verbatim by its ID (``read_chunk``)."""
    article_outline: ArticleOutline
    """An article's heading tree with chunk IDs (MCP, REST, and the agentic mode)."""
    resolve_library_id: ResolveLibraryId
    """Libraries matching a name (``resolve-library-id``)."""
    resolve_library_name: ResolveLibraryName
    """The one library a name means, for a tool given a name instead of an ID (#573)."""
    query_docs: QueryDocs
    """Whole chunks of one version within a size budget (``query-docs``)."""
    discard_pending_chunks: DiscardPendingChunks
    """Deletes the chunk rows of manifests the catalog holds as pending."""
    collect_chunks: CollectChunks
    """Collects chunk rows of manifests the catalog no longer knows, and unused chunk sets."""
    remove_chunks: RemoveChunks
    """Deletes the chunk rows of manifests the catalog deleted."""
    retag_articles: RetagArticles
    """Copies articles' current tags onto their chunk rows."""
    get_search_index_state: GetSearchIndexState
    """The full-text index's format, and whether a rebuild would change it."""
    get_vector_store_state: GetVectorStoreState
    """Whether the vector store can search, once an embedding model is configured."""
    rebuild_search_index: RebuildSearchIndex
    """Rebuilds the full-text index in the current format."""
    check_external_indexes: CheckExternalIndexes
    """Compares the external search and vector backends with the stored chunks (#352)."""
    rebuild_external_indexes: RebuildExternalIndexes
    """Writes the stored chunks and vectors to the external backends again (#352)."""
    get_library_retrieval: GetLibraryRetrieval
    """A library's retrieval mode and the one its searches use now."""
    list_modes: ListModes
    """The retrieval modes the instance can run now (#730)."""
    set_library_retrieval: SetLibraryRetrieval
    """Sets or clears a library's retrieval mode."""
    forget_library: ForgetLibrary
    """Drops what retrieval keeps for a removed library."""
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
    prune_hypotheses: PruneHypotheses
    """Deletes HyDE's cached answers past their TTL or of models no longer configured."""
    answer_question: AnswerQuestion
    """An agent answers a question from chosen libraries, with its sources (#428)."""
    get_answer_availability: GetAnswerAvailability
    """Whether agentic answers can run now, and why not."""
    get_account_retrieval: GetAccountRetrieval
    """An account's own default mode and the modes it may use (#731)."""
    set_account_retrieval: SetAccountRetrieval
    """Sets or clears an account's own default mode."""
    list_mode_rules: ListModeRules
    """The mode rules: which modes each role and group may use."""
    save_mode_rule: SaveModeRule
    """Sets the modes a role or a group may use."""
    remove_mode_rule: RemoveModeRule
    """Removes a role's or a group's stored mode rule."""

    @classmethod
    def build(
        cls,
        *,
        catalog: CatalogReads,
        stores: IndexStores,
        policy: SearchPolicy,
        providers: ModelProviders | None = None,
        spending: Spending | None = None,
        agents: Agents | None = None,
        clock: Clock | None = None,
        tracer: SearchTracer | None = None,
    ) -> Self:
        """Assemble the use cases around the given driven adapters.

        A retrieval mode can run when it has a pipeline and its roles are configured, and, for
        the hybrid modes, when ``stores.vectors`` (the vector store) can search. ``bm25`` is
        always there. Removing a manifest, or saving or forgetting a library's settings, forgets
        its cached agentic answers, whether the cache is on or off.

        The adapters come in one record per group, and each topic of ports has a sub-builder
        (docs/decisions/retrieval-sub-builders.md): the shared objects first, then searching,
        answering, chunk upkeep, mode administration and the AI side's administration.

        Args:
            catalog: What retrieval reads from the catalog.
            stores: The chunks, the full-text index, the vector store and the external backends.
            policy: Library roles, each library's mode, the mode rules, and how results are
                reranked and sized.
            providers: The AI providers and embedding settings; none without it.
            spending: The spend ledger, prices and limits; nothing is recorded without it.
            agents: The LLM writers of the agentic modes and HyDE, and their answer caches; none
                without it.
            clock: The time; the system clock without it.
            tracer: Observes every search and its stages; nothing is recorded without it.

        Returns:
            The module, its driving ports wired (``TypeError`` for a ``stores.vector_backend``
            without ``stores.vectors`` and ``stores.stored_vectors``).
        """
        agents = agents or Agents()
        shared = Foundation.build(
            catalog=catalog,
            stores=stores,
            policy=policy,
            providers=providers or ModelProviders(),
            spending=spending or Spending(),
            agents=agents,
            clock=clock,
            tracer=tracer,
        )
        searches = Searches.build(catalog=catalog, policy=policy, shared=shared)
        answers = Answers.build(catalog=catalog, policy=policy, agents=agents, shared=shared)
        upkeep = ChunkUpkeep.build(catalog=catalog, shared=shared)
        modes = ModeAdministration.build(catalog=catalog, policy=policy, shared=shared)
        ai = AiAdministration.build(catalog=catalog, policy=policy, shared=shared)
        return cls(
            search_docs=searches.search_docs,
            search_docs_text=searches.search_docs_text,
            search_all_libraries=searches.search_all_libraries,
            index_manifest=upkeep.index_manifest,
            get_chunk_sets=upkeep.get_chunk_sets,
            read_chunk=searches.read_chunk,
            article_outline=searches.article_outline,
            resolve_library_id=searches.resolve_library_id,
            resolve_library_name=searches.resolve_library_name,
            query_docs=searches.query_docs,
            discard_pending_chunks=upkeep.discard_pending_chunks,
            collect_chunks=upkeep.collect_chunks,
            remove_chunks=upkeep.remove_chunks,
            retag_articles=upkeep.retag_articles,
            get_search_index_state=upkeep.get_search_index_state,
            get_vector_store_state=modes.get_vector_store_state,
            rebuild_search_index=upkeep.rebuild_search_index,
            check_external_indexes=upkeep.check_external_indexes,
            rebuild_external_indexes=upkeep.rebuild_external_indexes,
            get_library_retrieval=modes.get_library_retrieval,
            list_modes=modes.list_modes,
            set_library_retrieval=modes.set_library_retrieval,
            forget_library=modes.forget_library,
            administration=ai.administration,
            open_embedding_space=ai.open_embedding_space,
            plan_embedding=ai.plan_embedding,
            embed_batch=ai.embed_batch,
            finish_embedding=ai.finish_embedding,
            list_unembedded_versions=ai.list_unembedded_versions,
            estimate_embedding=ai.estimate_embedding,
            get_embedding_progress=ai.get_embedding_progress,
            count_version_chunks=ai.count_version_chunks,
            get_ai_usage=ai.get_ai_usage,
            get_spend_history=ai.get_spend_history,
            prune_hypotheses=upkeep.prune_hypotheses,
            answer_question=answers.answer_question,
            get_answer_availability=answers.get_answer_availability,
            get_account_retrieval=modes.get_account_retrieval,
            set_account_retrieval=modes.set_account_retrieval,
            list_mode_rules=modes.list_mode_rules,
            save_mode_rule=modes.save_mode_rule,
            remove_mode_rule=modes.remove_mode_rule,
        )
