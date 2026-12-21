"""The vector half of a hybrid search: the query's embedding and the chunks nearest to it."""

import asyncio
import logging
from collections.abc import Sequence
from dataclasses import dataclass, field

from exactdocs.retrieval.constants._modes import QUERY_EMBEDDING_TIMEOUT
from exactdocs.retrieval.constants._spending import FREE_PROFILE_KINDS
from exactdocs.retrieval.errors import (
    EmbeddingFailedError,
    InvalidVectorError,
    ProviderUnsupportedError,
    RetiredEmbeddingSpaceError,
    UnknownEmbeddingSpaceError,
    VectorDimensionError,
    VectorStoreUnavailableError,
)
from exactdocs.retrieval.kinds import SpendScope
from exactdocs.retrieval.models import (
    EmbeddedTexts,
    EmbeddingSpace,
    FallbackReason,
    PipelineRequest,
    RetrievalMode,
    VectorHit,
)
from exactdocs.retrieval.ports.driven import SearchTracer, VectorIndex
from exactdocs.retrieval.use_cases._embedding import ConfiguredEmbedding, EmbeddingRuns
from exactdocs.retrieval.use_cases._pipelines._fusion import query_embedding_scopes
from exactdocs.retrieval.use_cases._tracing import UntracedSearches

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, kw_only=True)
class VectorHalf:
    """The vector half of a hybrid search: embeds the query and finds the chunks nearest to it.

    The query is embedded by the configured model, which must be the one that made the space
    searched, after the budgets it counts to are checked, and recorded to them. Whatever stops it
    answers why there is no vector instead (``FallbackReason``), so the search answers with BM25;
    cancellation still propagates. Nothing of a library with AI off is sent.
    """

    vectors: VectorIndex
    """The vector store."""
    runs: EmbeddingRuns
    """The configured embedding model, which embeds the query."""
    tracer: SearchTracer = field(default_factory=UntracedSearches)
    """Times the query's embedding (``<search>.embed_query``), without the query text."""
    timeout: float = QUERY_EMBEDDING_TIMEOUT
    """Seconds to wait for the query's embedding before answering with BM25."""

    async def nearest_hits(
        self, request: PipelineRequest, embed: str, mode: RetrievalMode, depth: int
    ) -> Sequence[VectorHit] | FallbackReason:
        """Embed ``embed`` and find the version's chunks whose vectors are nearest to it.

        Args:
            request: The search; its ``space`` is the one searched.
            embed: The text embedded: the query, or HyDE's hypothetical answer.
            mode: The mode searching, which labels the embedding's span.
            depth: How many chunks at most.

        Returns:
            The nearest chunks with their distances, nearest first, or why the vectors cannot be
            used.
        """
        space = request.space
        if space is None:  # no embedding model resolved when the gate looked
            return FallbackReason.EMBEDDING_UNAVAILABLE
        vector = await self.request_vector(request, space, embed, mode)
        if isinstance(vector, FallbackReason):
            return vector
        try:
            near = await self.vectors.nearest(
                space.id, request.version.manifest_id, vector, request.tag_filter, depth
            )
        except UnknownEmbeddingSpaceError, RetiredEmbeddingSpaceError:
            return FallbackReason.EMBEDDING_IN_PROGRESS  # retired by a switch of models meanwhile
        except VectorStoreUnavailableError:
            return FallbackReason.VECTOR_STORE_UNAVAILABLE
        except VectorDimensionError, InvalidVectorError:
            return FallbackReason.EMBEDDING_UNAVAILABLE  # the model answered an unusable vector
        return near

    async def request_vector(
        self, request: PipelineRequest, space: EmbeddingSpace, embed: str, mode: RetrievalMode
    ) -> tuple[float, ...] | FallbackReason:
        """Embed the query (or HyDE's answer) with the model that made ``space``.

        Args:
            request: The search.
            space: The space searched.
            embed: The text embedded.
            mode: The mode searching.

        Returns:
            The query's vector, or why there is none.
        """
        if not (await self.runs.providers.library_modes.ai_of(request.version.library)).enabled:
            return FallbackReason.MODE_UNAVAILABLE  # AI off: the query is never sent
        return await self.query_vector(
            space, embed, mode=mode, scopes=query_embedding_scopes(request), search=request.search
        )

    async def query_vector(
        self,
        space: EmbeddingSpace,
        embed: str,
        *,
        mode: RetrievalMode,
        scopes: Sequence[tuple[SpendScope, str]],
        search: str,
    ) -> tuple[float, ...] | FallbackReason:
        """Embed a text with the configured model, which must be the one that made ``space``.

        Checked against the budgets of ``scopes`` first (a paid model only), and recorded to them.

        Args:
            space: The space the vector will search.
            embed: The text embedded: the query, or HyDE's hypothetical answer.
            mode: The mode searching, which labels the embedding's span.
            scopes: (kind, ID) of each ledger scope the embedding counts to.
            search: The search it runs in, which names the span.

        Returns:
            The vector, or why there is none.
        """
        configured = await self.runs.configured()
        if configured is None:
            return FallbackReason.EMBEDDING_UNAVAILABLE
        if not configured.target.matches(space.spec):
            return FallbackReason.EMBEDDING_IN_PROGRESS  # the model changed since the gate
        spend = self.runs.spend
        paid = configured.target.profile_kind not in FREE_PROFILE_KINDS
        if spend is not None and paid and await spend.reached(scopes) is not None:
            return FallbackReason.LLM_BUDGET_REACHED  # as a paid rerank over budget (#95)
        try:
            embedded = await self._embedded(search, configured, embed, mode)
        except EmbeddingFailedError, ProviderUnsupportedError, TimeoutError:
            return FallbackReason.EMBEDDING_UNAVAILABLE
        if spend is not None:  # the one record of this call: the use case records no embedding
            await spend.record(
                scopes,
                ref=configured.ref,
                profile_kind=configured.target.profile_kind,
                input_tokens=embedded.input_tokens,
                requests=embedded.requests,
            )
        return (
            embedded.vectors[0]
            if len(embedded.vectors) == 1
            else FallbackReason.EMBEDDING_UNAVAILABLE
        )

    async def _embedded(
        self, search: str, configured: ConfiguredEmbedding, embed: str, mode: RetrievalMode
    ) -> EmbeddedTexts:
        """Embed the query, in its span; ``TimeoutError`` after ``timeout`` seconds.

        Args:
            search: The search it runs in, which names the span.
            configured: The embedding role, which made the space searched.
            embed: The text embedded: the query, or HyDE's hypothetical answer.
            mode: The mode searching, which labels the span.

        Returns:
            The query's vector and usage.

        Raises:
            EmbeddingFailedError: The model failed, or anything else went wrong building or
                calling it (a key the secret box cannot open, an adapter bug); only the error's
                type is kept, never its message, which may echo a request. ``CancelledError`` is
                no ``Exception``, so cancelling a search still propagates.
            ProviderUnsupportedError: This process cannot call the model.
        """
        stage = f"{search}.embed_query"
        with self.tracer.span(stage, mode=mode.value):
            async with asyncio.timeout(self.timeout):
                try:
                    model = await self.runs.model(configured)
                    return await model.embed_query(embed)
                except EmbeddingFailedError, ProviderUnsupportedError:
                    raise
                except Exception as error:  # never a failed search (RET-01)
                    # The class only: the message may echo a request, a key or the query.
                    logger.warning(
                        "%s search answers BM25: the query embedding raised %s",
                        mode.value,
                        type(error).__name__,
                    )
                    raise EmbeddingFailedError(str(configured.ref), type(error).__name__) from error
