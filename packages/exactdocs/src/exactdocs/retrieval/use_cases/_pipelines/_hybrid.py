"""The ``hybrid`` pipeline: BM25 and the vectors, fused."""

from collections.abc import Sequence
from dataclasses import dataclass, field, replace

from exactdocs.retrieval.constants._modes import QUERY_EMBEDDING_TIMEOUT, RRF_DEPTH
from exactdocs.retrieval.errors import IndexBackendUnavailableError
from exactdocs.retrieval.models import (
    EmbeddingSpace,
    FallbackReason,
    NativeRanking,
    PipelineAnswer,
    PipelineRequest,
    RetrievalMode,
    TextQuery,
    search_terms,
)
from exactdocs.retrieval.ports.driven import (
    ChunkRepository,
    NativeHybrid,
    NativeRerank,
    SearchIndex,
    SearchTracer,
    VectorIndex,
)
from exactdocs.retrieval.use_cases._embedding import EmbeddingRuns
from exactdocs.retrieval.use_cases._pipelines._fusion import bm25_answer, fused_answer
from exactdocs.retrieval.use_cases._pipelines._vector_half import VectorHalf
from exactdocs.retrieval.use_cases._results import leading_hit
from exactdocs.retrieval.use_cases._tracing import UntracedSearches


@dataclass(frozen=True, slots=True, kw_only=True)
class HybridPipeline:
    """Implements ``ports.driven.RetrievalPipeline`` for ``hybrid`` (RET-01): BM25 and vectors.

    The best ``RRF_DEPTH`` chunks of each half, both scoped to the version's manifest, are fused by
    a convex combination of their scores, each scaled to 0..1 (``convex_fusion``, #745), so exact
    identifiers BM25 finds stay near the top and paraphrases only the vectors find come in. The
    vector half always runs, also when BM25 matches nothing (a synonym the docs never use): there is
    no similarity floor, so a hybrid answer holds the nearest chunks of the version that pass the
    tag filter. The vectors are those of ``request.space``, the space the gate checked covers the
    version, and the query is embedded by the configured model, which must be the one that made that
    space. When the vectors cannot be used the search still answers, with BM25 and a
    ``fallback_reason``: ``embedding_in_progress`` while the space does not match the configured
    model (a switch of models), ``embedding_unavailable`` when the model failed, timed out or could
    not be built (an unopenable key), and ``vector_store_unavailable`` when the store cannot search.
    Cancellation still propagates. Nothing of a library with AI off is sent.
    """

    search: SearchIndex
    """The full-text half."""
    vectors: VectorIndex
    """The vector half."""
    chunks: ChunkRepository
    """Gives the text of chunks only the vectors found, for their snippets."""
    runs: EmbeddingRuns
    """The configured embedding model, which embeds the query."""
    tracer: SearchTracer = field(default_factory=UntracedSearches)
    """Times the query's embedding (``<search>.embed_query``), without the query text."""
    timeout: float = QUERY_EMBEDDING_TIMEOUT
    """Seconds to wait for the query's embedding before answering with BM25."""
    native: NativeHybrid | None = None
    """An external vector backend that fuses keyword and vector search itself (#352); it then
    ranks instead of ``convex_fusion``. ``None``: the two halves are fused here."""
    reranks: NativeRerank | None = None
    """The same backend when it also reranks with a ranker of its own (#473, Azure AI Search's
    semantic ranker): a search that asks for reranking (``request.rerank``) is then reranked by
    it, and ExactDocs' reranker leaves the answer as it is. ``None``: ExactDocs reranks, if
    anything does."""

    @property
    def vector_half(self) -> VectorHalf:
        """The vector half: embeds the query and finds the chunks nearest to it.

        Returns:
            The half over this pipeline's vector store, embedding model, tracer and timeout.
        """
        return VectorHalf(
            vectors=self.vectors, runs=self.runs, tracer=self.tracer, timeout=self.timeout
        )

    async def run(self, request: PipelineRequest) -> PipelineAnswer:
        """Fuse the BM25 and vector rankings of the version's chunks.

        Args:
            request: What to search; ``space`` is the space to search; with ``rerank``, a
                backend that reranks natively (``reranks``) reranks its hybrid answer.

        Returns:
            The best fused hits, or BM25's with the reason the vectors were not used.
        """
        return await self.fuse(request, embed=request.query, mode=RetrievalMode.HYBRID)

    async def fuse(
        self, request: PipelineRequest, *, embed: str, mode: RetrievalMode
    ) -> PipelineAnswer:
        """Fuse BM25 on the query with the vectors nearest to ``embed``'s embedding.

        HyDE (``HydePipeline``) embeds its hypothetical answer instead of the query; BM25 always
        searches the query itself, so exact identifiers keep their weight.

        Args:
            request: What to search; ``space`` is the space to search.
            embed: The text whose embedding the vector half searches by.
            mode: The mode a fused answer is reported as (``hybrid``, ``hybrid_hyde``).

        Returns:
            The best fused hits, or BM25's with the reason the vectors were not used.
        """
        if self.native is not None:
            return await self._natively(self.native, request, embed, mode)
        manifest = request.version.manifest_id
        # One more than is fused tells whether the BM25 half was cut short.
        depth = max(RRF_DEPTH, request.limit) + 1
        found = await self.search.search(manifest, request.query, request.tag_filter, depth)
        near = await self.vector_half.nearest_hits(request, embed, mode, RRF_DEPTH)
        if isinstance(near, FallbackReason):
            return bm25_answer(found, request.limit, near)
        return await fused_answer(self.chunks, request, found, near, mode)

    async def _natively(
        self, native: NativeHybrid, request: PipelineRequest, embed: str, mode: RetrievalMode
    ) -> PipelineAnswer:
        """Let the backend rank the query's words and its vector together.

        When the search asks for reranking and the backend reranks natively (``reranks``), it
        also reranks the answer with its own ranker; the answer then says how many hits it
        reordered (``reranked``), and ExactDocs' reranker does not rerank them again. The same
        fallbacks as ``fuse``: BM25 answers, with the reason, when there is no vector (or the
        backend does not answer, ``vector_store_unavailable``).

        Args:
            native: The backend.
            request: What to search; ``space`` is the space to search.
            embed: The text whose embedding is searched by.
            mode: The mode the answer is reported as.

        Returns:
            The backend's hits, or BM25's with the reason the backend was not used.
        """
        manifest = request.version.manifest_id
        space = request.space
        reason: FallbackReason = FallbackReason.EMBEDDING_UNAVAILABLE
        if space is not None:
            vector = await self.vector_half.request_vector(request, space, embed, mode)
            if not isinstance(vector, FallbackReason):
                terms = tuple(search_terms(request.query))
                query = TextQuery(text=request.query, terms=terms)
                try:
                    ranking = await self._ranked(native, request, space, query, vector)
                except IndexBackendUnavailableError:
                    reason = FallbackReason.VECTOR_STORE_UNAVAILABLE
                else:
                    by_ranker = {h.chunk_id for h in ranking.hits[: ranking.reranked]}
                    ranked = [h for h in ranking.hits if h.manifest_id == manifest]
                    stored = await self.chunks.get_many(manifest, [h.chunk_id for h in ranked])
                    hits = [
                        leading_hit(h.chunk_id, h.score, stored[h.chunk_id].chunk.content, terms)
                        for h in ranked
                        if h.chunk_id in stored
                    ]
                    kept = hits[: request.limit]
                    return PipelineAnswer(
                        mode=mode,
                        hits=tuple(kept),
                        candidates=len(hits),
                        reranked=sum(1 for h in kept if h.chunk_id in by_ranker),
                        complete=len(hits) <= request.limit,
                    )
            else:
                reason = vector
        depth = request.limit + 1
        found = await self.search.search(manifest, request.query, request.tag_filter, depth)
        return bm25_answer(found, request.limit, reason)

    async def _ranked(
        self,
        native: NativeHybrid,
        request: PipelineRequest,
        space: EmbeddingSpace,
        query: TextQuery,
        vector: Sequence[float],
    ) -> NativeRanking:
        """Ask the backend for its hybrid answer, reranked by it when the search asks for that.

        Args:
            native: The backend.
            request: The search: its version, tag filter, limit and rerank flag.
            space: The space searched.
            query: The query and its terms.
            vector: The query's vector.

        Returns:
            The backend's hits; ``reranked`` 0 unless its own ranker reordered some.
        """
        manifests = [request.version.manifest_id]
        depth = request.limit + 1  # one more tells whether the answer was cut short
        if request.rerank and self.reranks is not None:
            return await self.reranks.hybrid_reranked(
                space, manifests, query, vector, request.tag_filter, depth
            )
        hits = await native.hybrid(space, manifests, query, vector, request.tag_filter, depth)
        return NativeRanking(hits=tuple(hits), reranked=0)

    async def nearest_only(self, request: PipelineRequest) -> PipelineAnswer:
        """Rank the version's chunks by their vectors alone (``vector``): no BM25 half.

        The score is the cosine similarity (1 minus the distance). When the vectors cannot be
        used, BM25 answers with the reason, as ``fuse`` does.

        Args:
            request: What to search; ``space`` is the space to search.

        Returns:
            The nearest chunks, each with its vector rank, or BM25's with the reason.
        """
        near = await self.vector_half.nearest_hits(
            request, request.query, RetrievalMode.VECTOR, request.limit + 1
        )
        if isinstance(near, FallbackReason):
            depth = request.limit + 1  # one more tells whether the answer was cut short
            found = await self.search.search(
                request.version.manifest_id, request.query, request.tag_filter, depth
            )
            return bm25_answer(found, request.limit, near)
        kept = near[: request.limit]
        stored = await self.chunks.get_many(request.version.manifest_id, [h.chunk_id for h in kept])
        terms = search_terms(request.query)
        hits = [
            replace(
                leading_hit(h.chunk_id, 1.0 - h.distance, stored[h.chunk_id].chunk.content, terms),
                vector_rank=rank,
            )
            for rank, h in enumerate(kept, start=1)
            if h.chunk_id in stored
        ]
        return PipelineAnswer(
            mode=RetrievalMode.VECTOR,
            hits=tuple(hits),
            candidates=len(near),
            reranked=0,
            complete=len(near) <= request.limit,
        )
