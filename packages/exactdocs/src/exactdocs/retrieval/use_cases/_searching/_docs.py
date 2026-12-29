"""Search one exact version of a library (``search_docs``)."""

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field, replace

from exactdocs.retrieval.constants._doubts import MAX_MISSING_WORDS, RESULT_SPARES
from exactdocs.retrieval.constants._modes import SEARCH_DOCS
from exactdocs.retrieval.constants._queries import (
    DEFAULT_SEARCH_LIMIT,
    PATH_PREFIX_POOL,
    RERANKED_SEARCH_LIMIT,
)
from exactdocs.retrieval.dtos import (
    CoverageOut,
    RankedChunkOut,
    RetrievalOut,
    SearchDocsQuery,
    SearchDocsResult,
    SearchResultOut,
)
from exactdocs.retrieval.models import (
    Access,
    ChunkId,
    ModeChoice,
    PipelineAnswer,
    RerankWith,
    ResultGrouping,
    RetrievalMode,
    SearchableVersion,
    StoredChunk,
    TagFilter,
)
from exactdocs.retrieval.ports.driven import (
    AccessPolicy,
    ChunkRepository,
    DefaultVersions,
    LibraryVersions,
    SearchableVersions,
    SearchSpan,
    SearchTracer,
)
from exactdocs.retrieval.use_cases._access import require
from exactdocs.retrieval.use_cases._modes import RetrievalModes
from exactdocs.retrieval.use_cases._results import chunks_of, grouped
from exactdocs.retrieval.use_cases._search_text import SearchText
from exactdocs.retrieval.use_cases._searching._doubts import (
    missing_words,
    rated,
    related_libraries,
    useful_hits,
)
from exactdocs.retrieval.use_cases._searching._prefix import inside_prefix
from exactdocs.retrieval.use_cases._searching._versions import asked_version
from exactdocs.retrieval.use_cases._tracing import UntracedSearches


@dataclass(frozen=True, slots=True, kw_only=True)
class SearchDocsUseCase:
    """Implements ``ports.driving.SearchDocs``."""

    versions: SearchableVersions
    """Resolves the asked version to the manifest the search reads."""
    modes: RetrievalModes
    """Picks the mode and runs its pipeline."""
    chunks: ChunkRepository
    """Reads the hits' chunks."""
    known: LibraryVersions | None = None
    """The library's imported versions: a ref with or without a leading ``v`` finds its version,
    and a ref that names none is told them (#605); only the exact ref without it."""
    defaults: DefaultVersions | None = None
    """Every library's default version, to name those of the same repository when a search is
    doubtful (#1199); without it none is named."""
    tracer: SearchTracer = field(default_factory=UntracedSearches)
    """Observes the search and its stages (traces); records nothing by default."""
    access: AccessPolicy
    """Decides what the caller may do with the library."""

    async def __call__(
        self, query: SearchDocsQuery, *, caller: str | None = None
    ) -> SearchDocsResult:
        """Search the active manifest of one exact version; never fall back to another version.

        Args:
            query: The search.
            caller: The account searching; ``None`` for a stdio MCP process.

        Returns:
            The results of the one version searched.
        """
        found, _ = await self.with_chunks(query, caller=caller)
        return found

    async def with_chunks(
        self, query: SearchDocsQuery, *, caller: str | None = None
    ) -> tuple[SearchDocsResult, list[RankedChunkOut]]:
        """Search as ``__call__`` does, and keep the results' chunks in the search's rank (#748).

        Args:
            query: The search.
            caller: The account searching; ``None`` for a stdio MCP process.

        Returns:
            The results, and the same results with their chunks' text, best first before any
            grouping.
        """
        await require(self.access, query.library, Access.READ)
        # Built only to refuse a whitespace-only query (EmptySearchTextError).
        text = SearchText(value=query.query)
        choice = await self.modes.choose(asked=query.mode, library=query.library, caller=caller)
        with self.tracer.span(
            SEARCH_DOCS,
            mode=choice.mode.value,
            query=text.value,
            library=query.library,
            ref=query.ref,
        ) as whole:
            return await self._search(query, text, choice, whole, caller)

    async def _search(
        self,
        query: SearchDocsQuery,
        text: SearchText,
        choice: ModeChoice,
        whole: SearchSpan,
        caller: str | None,
    ) -> tuple[SearchDocsResult, list[RankedChunkOut]]:
        """Resolve the version, rank its chunks and load the shown ones, one span per stage.

        Args:
            query: The search as asked.
            text: Its validated query text.
            choice: The retrieval mode it runs in.
            whole: The search's span, told which mode answered.
            caller: The account searching.

        Returns:
            The results of the one version searched, and the same with their chunks in the
            search's rank; a ref that names no version raises ``asked_version``'s error.
        """
        with self.tracer.span(f"{SEARCH_DOCS}.version", mode=choice.mode.value):
            version, notes = await asked_version(
                self.versions, self.known, query.library, query.ref
            )
        # Only a search that will run counts against the caller's limits; every stage after this
        # one sees the same choice.
        tag_filter = TagFilter(tags=tuple(query.tags), match=query.tags_match)
        choice = await self.modes.budgets.within_budget(
            choice,
            library=version.library,
            caller=caller,
            version=version,
            query=text.value,
            tag_filter=tag_filter,
            limit=query.limit or DEFAULT_SEARCH_LIMIT,
        )
        prefix = query.path_prefix
        # A prefix narrows a deeper ranking (the backends filter tags, not paths); the agentic
        # explorer is not asked for more picks than shown, only its picks are filtered.
        pool = query.limit or DEFAULT_SEARCH_LIMIT
        if prefix and choice.mode is not RetrievalMode.AGENTIC:
            pool = max(pool, PATH_PREFIX_POOL)
        elif choice.mode is not RetrievalMode.AGENTIC and (
            not choice.rerank or pool >= choice.rerank_top_n
        ):
            pool += RESULT_SPARES  # a reranker's candidates are spares when it takes more
        with self.tracer.span(f"{SEARCH_DOCS}.rank", mode=choice.mode.value) as rank:
            answer = await self.modes.run(choice, version, text.value, tag_filter, pool)
            rank.answered_by(answer.mode.value)
        read: Mapping[ChunkId, StoredChunk] = {}
        if prefix:
            with self.tracer.span(f"{SEARCH_DOCS}.path_prefix", mode=answer.mode.value):
                answer, read = await inside_prefix(self.chunks, version, answer, prefix)
        if choice.rerank:  # a stage of its own; it records neither the query nor any text
            stage = "judge" if choice.reranker is RerankWith.JUDGE else "rerank"
            with self.tracer.span(f"{SEARCH_DOCS}.{stage}", mode=answer.mode.value):
                answer, reread = await self.modes.reranks.rerank(
                    choice, version, text.value, answer
                )
            read = {**read, **reread}
        scored = {hit.chunk_id for hit in answer.hits[: answer.reranked]}
        with self.tracer.span(f"{SEARCH_DOCS}.chunks", mode=answer.mode.value):
            if answer.mode is not RetrievalMode.AGENTIC:  # the explorer's picks stay as they are
                answer, read = await self._useful(query, choice, version, answer, read)
            # Unasked, a reranked answer is cut to its best three: as good as ten unreranked (#734).
            answer = answer.cut(
                query.limit or (RERANKED_SEARCH_LIMIT if answer.reranked else DEFAULT_SEARCH_LIMIT)
            )
            stored = await chunks_of(self.chunks, version, answer, read)
        whole.answered_by(answer.mode.value)
        if answer.fallback_reason is not None:
            self.tracer.fallback(mode=answer.mode.value, reason=answer.fallback_reason.value)
        # A chunk gone since the search (the manifest was collected) leaves no result, and is not
        # counted as a candidate either, so results and coverage stay consistent.
        ranked = [
            RankedChunkOut(
                result=SearchResultOut.from_models(version, stored[hit.chunk_id], hit),
                content=stored[hit.chunk_id].chunk.content,
            )
            for hit in answer.hits
            if hit.chunk_id in stored
        ]
        results = [r.result for r in ranked]
        if query.group_by is ResultGrouping.ARTICLE:
            results = grouped(results, lambda r: r.article_path)
        found = SearchDocsResult(
            library=version.library,
            version=version.version,
            commit_sha=version.commit_sha,
            retrieval=RetrievalOut.of(
                choice,
                answer.mode,
                reason=answer.fallback_reason,
                cache_hit=answer.cache_hit,
                reranked=answer.reranked > 0,
                weak_match=answer.weak_match,
            ),
            coverage=CoverageOut(
                candidates=answer.candidates - (len(answer.hits) - len(ranked)),
                reranked=answer.reranked,
                complete=answer.complete,
            ),
            results=results,
            notes=notes,
        )
        return await self._with_doubts(found, text, ranked, version, scored), ranked

    async def _useful(
        self,
        query: SearchDocsQuery,
        choice: ModeChoice,
        version: SearchableVersion,
        answer: PipelineAnswer,
        read: Mapping[ChunkId, StoredChunk],
    ) -> tuple[PipelineAnswer, Mapping[ChunkId, StoredChunk]]:
        """Leave out bare headings and repeated texts; rank deeper when the spares do not suffice.

        Args:
            query: The search.
            choice: The retrieval mode it ran in.
            version: The version searched.
            answer: The ranking, ``RESULT_SPARES`` deeper than shown.
            read: Chunks read earlier in this search, by ID.

        Returns:
            The hits kept (``useful_hits``) and the chunks read. A reranked search and one with a
            path prefix ranked deep already; any other ranks once more, in the mode that answered
            and not reranked, when what was left out leaves it short and more chunks match. When
            every hit is a bare heading they all stay: an empty answer would say that the version
            has no match.
        """
        kept, read = await useful_hits(self.chunks, version, answer, read)
        wanted = min(query.limit or DEFAULT_SEARCH_LIMIT, len(answer.hits))
        ranked_deep = answer.complete or answer.reranked > 0 or bool(query.path_prefix)
        if len(kept.hits) >= wanted or ranked_deep:
            return (rated(answer, kept, choice) if kept.hits else answer), read
        deeper = await self.modes.run(
            replace(choice, mode=answer.mode, rerank=False),
            version,
            SearchText(value=query.query).value,
            TagFilter(tags=tuple(query.tags), match=query.tags_match),
            PATH_PREFIX_POOL,
        )
        if deeper.mode is answer.mode:  # a cheaper one says itself why it answered
            deeper = replace(deeper, fallback_reason=answer.fallback_reason)
        kept, read = await useful_hits(self.chunks, version, deeper, read)
        return (kept if kept.hits else deeper), read

    async def _with_doubts(
        self,
        found: SearchDocsResult,
        text: SearchText,
        ranked: Sequence[RankedChunkOut],
        version: SearchableVersion,
        scored: Collection[ChunkId],
    ) -> SearchDocsResult:
        """Say which words of the query the results miss, and which libraries may hold them.

        Args:
            found: The search's result.
            text: The query.
            ranked: The results with their chunks.
            version: The version searched.
            scored: The chunks a reranker read, shown or left out since.

        Returns:
            The result with ``missing_words``, unless a reranker read one shown (its score says
            more than which words they hold), and ``related_libraries`` when there is a doubt.
        """
        unread = ranked and not any(r.result.chunk_id in scored for r in ranked)
        texts = (" ".join([*r.result.heading_path, r.content]) for r in ranked)
        missing = missing_words(text.value, texts) if unread else ()
        related: list[str] = []
        if self.defaults is not None and (missing or not ranked or found.retrieval.weak_match):
            related = await related_libraries(self.defaults, self.access, version)
        return found.model_copy(
            update={
                "missing_words": list(missing[:MAX_MISSING_WORDS]),
                "related_libraries": related,
            }
        )
