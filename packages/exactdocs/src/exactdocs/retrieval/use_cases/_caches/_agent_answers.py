"""The agentic answer cache: an earlier answer to a similar question (#100)."""

import logging
from collections.abc import Awaitable, Callable, Sequence
from contextlib import suppress
from dataclasses import dataclass, replace

from exactdocs.retrieval.constants._cache import (
    BM25_SIMILARITY,
    DEFAULT_AGENT_CACHE_THRESHOLD,
    DEFAULT_BM25_CACHE_THRESHOLD,
)
from exactdocs.retrieval.constants._modes import QUERY_EMBEDDING_TIMEOUT
from exactdocs.retrieval.errors import AgentCacheError
from exactdocs.retrieval.kinds import AgentCacheAudience
from exactdocs.retrieval.models import (
    AgentBounds,
    AgentCacheLookup,
    AgentCacheScope,
    BudgetLimit,
    CachedAgentAnswer,
    CachedPick,
    CachedQuestion,
    ChunkId,
    ModelRef,
    SearchableVersion,
    TagFilter,
)
from exactdocs.retrieval.ports.driven import AgentAnswerCache
from exactdocs.retrieval.use_cases._agentic import caller_audience
from exactdocs.retrieval.use_cases._caches._best_answer import best_answer
from exactdocs.retrieval.use_cases._caches._question_embedding import QuestionEmbedding
from exactdocs.retrieval.use_cases._embedding import ConfiguredEmbedding, EmbeddingRuns
from exactdocs_kernel import Clock

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, kw_only=True)
class AgentAnswerCaching:
    """Answers an agentic search from an earlier answer to a similar question (RET-05, #100).

    Answers are kept per scope (``AgentCacheScope``): the pinned version's manifest, the ``llm``
    model, and a fingerprint of the tag filter, the agent's limits, the cache format and the
    space questions are compared in. A re-sync (a new manifest), another model, filter or
    setting is another scope, so it never reuses an answer; the use cases also forget a removed
    manifest's answers and a library's when its settings change, and the nightly upkeep prunes
    them by age. Only a question asked again hits (``CachedQuestion.similarity``): the same
    guards (numbers, versions, negations) and the same content terms in the same order, any
    inflection; with an embedding model, the cosine of the two questions' embeddings must also
    clear ``threshold``, as a confirmation, never as a bridge across different terms. The most
    similar at or above ``threshold`` whose picks the version still holds is the hit; its
    picks are checked again against the manifest and the filter before they are shown.

    A cache that fails is a miss (logged by class only); a question embedding that fails or
    that a budget refuses leaves the lexical similarity alone. The question is stored as
    HMACs under ``key`` and, with an embedding model, its embedding; never its text.
    """

    cache: AgentAnswerCache
    """The stored answers."""
    key: bytes
    """The instance's key for the HMACs of the questions (from its secret key)."""
    clock: Clock
    """Stamps the answers; the TTL counts from it."""
    runs: EmbeddingRuns | None = None
    """The instance's embedding model, which embeds the question; ``None``: lexical only."""
    threshold: float | None = None
    """How similar (0 to 1) a question must be to a cached one to reuse its answer; ``None``:
    ``DEFAULT_AGENT_CACHE_THRESHOLD`` with an embedding model, else
    ``DEFAULT_BM25_CACHE_THRESHOLD``."""
    audience: AgentCacheAudience = AgentCacheAudience.LIBRARY
    """Who shares answers: ``library`` (every caller of the version) or ``caller``."""
    timeout: float = QUERY_EMBEDDING_TIMEOUT
    """Seconds to wait for the question's embedding before comparing words only."""

    @property
    def _embedding(self) -> QuestionEmbedding:
        """Embeds the question with ``runs`` within ``timeout``.

        Returns:
            The question embedding.
        """
        return QuestionEmbedding(runs=self.runs, timeout=self.timeout)

    async def similarity_space(self) -> str:
        """Name the space questions are compared in now.

        Returns:
            The embedding model's identity, or ``bm25`` without one.
        """
        configured = await self._configured()
        return BM25_SIMILARITY if configured is None else configured.target.identity

    async def _configured(self) -> ConfiguredEmbedding | None:
        """Resolve the embedding role, if questions are compared with it.

        Returns:
            The role, or ``None``.
        """
        return None if self.runs is None else await self.runs.configured()

    async def lookup(
        self,
        version: SearchableVersion,
        query: str,
        tag_filter: TagFilter,
        limit: int,
        *,
        model: ModelRef,
        bounds: AgentBounds,
        caller: str | None,
        own: Sequence[BudgetLimit] = (),
        repo_guidance: str = "off",
        held: Callable[[Sequence[CachedPick]], Awaitable[Sequence[ChunkId]]],
    ) -> AgentCacheLookup:
        """Find the most similar cached question of the search's scope, if similar enough.

        The scope is read first, then its answers are compared by words: only the same question
        re-asked (the same guards and content terms) can hit. With no such answer nothing is
        embedded (``store`` embeds the question if the agent answers). With one and an embedding
        model, the question is embedded to confirm it: its cosine with the cached question must
        clear the threshold too. The embedding is made after the budgets it counts to are
        checked (the instance's, the library's and the caller's, the same ones the LLM step is
        checked against); when it fails or a budget refuses it, the words decide.

        Args:
            version: The version searched.
            query: The query text.
            tag_filter: The search's tag filter.
            limit: How many chunks the pipeline is asked for: an answer asked for fewer is
                not reused.
            model: The ``llm`` role's model.
            bounds: The agent's limits.
            caller: The account searching (a paid question embedding counts to it).
            own: The library's own budgets, as the search read them.
            repo_guidance: The library's repo guidance (part of the scope).
            held: Says which of an answer's picks the pinned version holds under the filter.

        Returns:
            The lookup: the hit, if any, and what a miss is stored under.
        """
        configured = await self._configured()
        threshold = self._threshold(configured)
        scope = AgentCacheScope.of(
            version=version,
            model=model,
            tag_filter=tag_filter,
            bounds=bounds,
            similarity=BM25_SIMILARITY if configured is None else configured.target.identity,
            audience=self._audience(caller),
            repo_guidance=repo_guidance,
        )
        question = CachedQuestion.of(query, key=self.key)
        miss = AgentCacheLookup(
            scope=scope, question=question, query=query, caller=caller, own=tuple(own)
        )
        try:
            entries = await self._cache_call(self.cache.scoped(scope))
        except AgentCacheError:  # never a failed search: the agent answers
            return miss
        # Only the same question re-asked can hit (``CachedQuestion.similarity``): words find
        # the candidates, and an embedding, when there is one, only confirms them.
        candidates = [
            e for e in entries if e.limit >= limit and question.similarity(e.question) >= threshold
        ]
        if not candidates:
            return miss  # nothing could serve: nothing is embedded
        if configured is not None:
            vector = await self._embedding.embedded(version, query, configured, caller, own)
            miss = replace(miss, embedded=True)
            if vector is not None:  # else the words decide (a failure or a budget)
                question = replace(question, vector=vector)
                miss = replace(miss, question=question)
        found = await best_answer(question, candidates, threshold, held)
        if found is None:
            return miss
        return replace(miss, hit=found[1], similarity=found[0])

    def _threshold(self, configured: ConfiguredEmbedding | None) -> float:
        """Say how similar a question must be in this space.

        Args:
            configured: The embedding role, if any.

        Returns:
            The operator's threshold, else the default of the space.
        """
        if self.threshold is not None:
            return self.threshold
        return DEFAULT_BM25_CACHE_THRESHOLD if configured is None else DEFAULT_AGENT_CACHE_THRESHOLD

    def _audience(self, caller: str | None) -> str:
        """Name who shares the answers of a search: everyone, or the caller alone.

        Args:
            caller: The account searching; ``None`` for a stdio MCP process.

        Returns:
            Empty with ``scope = "library"``; with ``"caller"``, an HMAC of the caller (never
            the account name itself).
        """
        return (
            caller_audience(caller, key=self.key)
            if self.audience == AgentCacheAudience.CALLER
            else ""
        )

    async def store(
        self,
        version: SearchableVersion,
        lookup: AgentCacheLookup,
        picks: Sequence[CachedPick],
        *,
        limit: int,
        candidates: int,
        complete: bool,
    ) -> None:
        """Keep an agent's answer for similar questions; a cache that fails keeps nothing.

        A question the lookup did not embed (its scope held nothing to compare with) is
        embedded now, so later questions can be compared with it by meaning.

        Args:
            version: The version searched (its library's budgets apply to the embedding).
            lookup: The search's lookup (its scope and question).
            picks: The picks the pinned version held, best first.
            limit: How many chunks the agent was asked for.
            candidates: How many chunks it looked at.
            complete: False when it picked more than ``limit``.
        """
        question = lookup.question
        configured = await self._configured()
        if (
            not lookup.embedded
            and configured is not None
            and configured.target.identity == lookup.scope.similarity
        ):
            vector = await self._embedding.embedded(
                version, lookup.query, configured, lookup.caller, lookup.own
            )
            question = replace(question, vector=vector)
        answer = CachedAgentAnswer(
            scope=lookup.scope,
            question=question,
            picks=tuple(picks),
            limit=limit,
            candidates=candidates,
            complete=complete,
            created_at=self.clock.now(),
        )
        with suppress(AgentCacheError):  # costs an agent run next time only
            await self._cache_call(self.cache.put(answer))

    async def _cache_call[T](self, call: Awaitable[T]) -> T:
        """Await a call to the cache, turning any failure into ``AgentCacheError``.

        Args:
            call: The call.

        Returns:
            Its result.

        Raises:
            AgentCacheError: The call failed; only the error's class is logged, never its
                message, which may hold stored text.
        """
        try:
            return await call
        except Exception as error:
            logger.warning("the agentic answer cache failed: %s", type(error).__name__)
            raise AgentCacheError(type(error).__name__) from error
