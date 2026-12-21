"""Search across libraries: one ranking of every searched default version (#428)."""

import asyncio
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace

from exactdocs.retrieval.constants._modes import RRF_DEPTH, SEARCH_ALL
from exactdocs.retrieval.constants._queries import (
    MAX_SEARCHED_LIBRARIES,
    PATH_PREFIX_POOL,
    PHRASE_POOL,
)
from exactdocs.retrieval.dtos import LibrarySearchResultOut, SearchAllQuery, SearchAllResult
from exactdocs.retrieval.models import (
    ChunkId,
    ManifestHit,
    QuotedPhrases,
    RetrievalMode,
    SearchableVersion,
    TagFilter,
    search_terms,
)
from exactdocs.retrieval.ports.driven import (
    AccessPolicy,
    ChunkRepository,
    DefaultVersions,
    SearchableVersions,
    SearchIndex,
    SearchTracer,
)
from exactdocs.retrieval.use_cases._access import default_versions
from exactdocs.retrieval.use_cases._across._choice import AcrossModes
from exactdocs.retrieval.use_cases._across._nearest import Nearest
from exactdocs.retrieval.use_cases._across._ranked import Ranked
from exactdocs.retrieval.use_cases._across._ranking import (
    coverage_across,
    facets,
    ranked_across,
    shown_across,
)
from exactdocs.retrieval.use_cases._modes import RetrievalModes
from exactdocs.retrieval.use_cases._results import leading_hit
from exactdocs.retrieval.use_cases._search_text import SearchText
from exactdocs.retrieval.use_cases._tracing import UntracedSearches


@dataclass(frozen=True, slots=True, kw_only=True)
class SearchAllLibrariesUseCase:
    """Implements ``ports.driving.SearchAllLibraries`` (#428: ``bm25``, ``vector``, ``hybrid``).

    BM25 ranks the chunks of every searched default version together in one full-text query. The
    vector modes embed the query once with the instance's embedding model and rank the chunks of
    every searched version its space covers by their distance to it, nearest first across the
    versions (one space, so the distances compare); ``hybrid`` fuses both rankings with reciprocal
    rank fusion. A library with AI off, or whose version the model has not embedded yet, is left
    out of the vector ranking and named in ``libraries_without_vectors``. When the vectors cannot
    be used at all, BM25 answers with the reason, as in a search of one version.
    """

    defaults: DefaultVersions
    """Every library's default version."""
    versions: SearchableVersions
    """Resolves a ``library`` filter to its default version."""
    search: SearchIndex
    """The full-text index, searched over all manifests at once."""
    chunks: ChunkRepository
    """Reads the hits' chunks."""
    tracer: SearchTracer = field(default_factory=UntracedSearches)
    """Observes the search and its stages (traces); records nothing by default."""
    access: AccessPolicy
    """Decides what the caller may do with the library."""
    modes: RetrievalModes | None = None
    """The vector store and the embedding model the vector modes search with; without them only
    ``bm25`` runs."""

    @property
    def _across(self) -> AcrossModes:
        """The modes this search can run, its vector ranking and how it is reported.

        Returns:
            The modes over ``modes``.
        """
        return AcrossModes(modes=self.modes)

    async def __call__(
        self, query: SearchAllQuery, *, caller: str | None = None
    ) -> SearchAllResult:
        """Rank the chunks of the chosen default versions together; count the matches per library.

        With libraries chosen, every library is still resolved: the counts stay global, which a
        facet needs.

        Args:
            query: The query, the mode, the libraries, the filters and the limit.
            caller: The account searching (a paid query embedding counts to it); ``None`` for a
                stdio MCP process.

        Returns:
            The results across libraries and the matches per library.
        """
        text = SearchText(value=query.query)
        mode = await self._across.mode(query.mode, caller)
        libraries = ",".join(query.chosen) or None
        with self.tracer.span(
            SEARCH_ALL, mode=mode.value, query=text.value, library=libraries
        ) as whole:
            result = await self._search(query, text, mode, caller)
            whole.answered_by(result.retrieval.mode.value)
            return result

    async def _scope(
        self, query: SearchAllQuery, mode: RetrievalMode
    ) -> tuple[dict[str, SearchableVersion], dict[str, SearchableVersion], int]:
        """Resolve the default versions searched and counted.

        Args:
            query: The search as asked.
            mode: The mode it runs in.

        Returns:
            The versions ranked (the chosen libraries', or every readable one's), the versions
            counted (every readable one's, the chosen ones included), by manifest, and how many
            readable libraries were left out because there are too many.
        """
        with self.tracer.span(f"{SEARCH_ALL}.versions", mode=mode.value):
            return await default_versions(
                self.defaults, self.versions, self.access, query.chosen, MAX_SEARCHED_LIBRARIES
            )

    async def _search(
        self, query: SearchAllQuery, text: SearchText, mode: RetrievalMode, caller: str | None
    ) -> SearchAllResult:
        """Resolve the default versions, rank and count, then load the shown chunks.

        Args:
            query: The search as asked.
            text: Its validated query text.
            mode: The mode asked for.
            caller: The account searching.

        Returns:
            The results across the libraries, with a facet per library.
        """
        tag_filter = TagFilter(tags=tuple(query.tags), match=query.tags_match)
        scope, searched, omitted = await self._scope(query, mode)
        # A prefix narrows a deeper ranking, as in a search of one version; so do quoted phrases
        # where the vectors rank (BM25 keeps only the chunks that hold them already).
        limit = max(query.limit, PATH_PREFIX_POOL) if query.path_prefix else query.limit
        if mode.needs_vectors and QuotedPhrases.of(text.value):
            limit = max(limit, PHRASE_POOL)
        near = Nearest()
        if mode.needs_vectors:
            depth = limit + 1 if mode is RetrievalMode.VECTOR else RRF_DEPTH
            with self.tracer.span(f"{SEARCH_ALL}.vectors", mode=mode.value):
                near = await self._across.nearest(
                    scope, text.value, tag_filter, depth, mode=mode, caller=caller
                )
        answered = RetrievalMode.BM25 if near.reason is not None else mode
        # One more than is kept tells whether the answer was cut short.
        bm25_depth = (max(RRF_DEPTH, limit) if answered is RetrievalMode.HYBRID else limit) + 1
        with self.tracer.span(f"{SEARCH_ALL}.rank", mode=answered.value):
            found_hits, counts = await asyncio.gather(
                self._bm25(answered, scope, text.value, tag_filter, bm25_depth),
                self.search.count_many(list(searched), text.value, tag_filter),
            )
        ranked, candidates, complete = ranked_across(answered, found_hits, near, limit)
        results = await self._results(ranked, scope, text.value, answered)
        return SearchAllResult(
            retrieval=self._across.report(query, mode, answered, near.reason),
            coverage=coverage_across(
                query, results, candidates - (len(ranked) - len(results)), complete=complete
            ),
            libraries_searched=len(searched),
            libraries_omitted=omitted,
            libraries_without_vectors=list(near.without),
            libraries=facets(counts, searched),
            results=shown_across(query, results),
        )

    async def _bm25(
        self,
        mode: RetrievalMode,
        scope: Mapping[str, SearchableVersion],
        text: str,
        tag_filter: TagFilter,
        depth: int,
    ) -> Sequence[ManifestHit]:
        """Rank the scope's chunks with BM25, unless the mode answering has no BM25 ranking.

        Args:
            mode: The mode answering.
            scope: The versions searched, by manifest.
            text: The query.
            tag_filter: Which chunks may be returned.
            depth: How many hits at most.

        Returns:
            The hits, best first; none for ``vector``.
        """
        if mode is RetrievalMode.VECTOR:
            return ()
        return await self.search.search_many(list(scope), text, tag_filter, depth)

    async def _results(
        self,
        ranked: Sequence[Ranked],
        scope: Mapping[str, SearchableVersion],
        text: str,
        mode: RetrievalMode,
    ) -> list[LibrarySearchResultOut]:
        """Read the kept chunks and build their results.

        Args:
            ranked: The chunks kept, best first.
            scope: The versions searched, by manifest.
            text: The query, whose terms mark the snippets of chunks only the vectors found.
            mode: The mode answering.

        Returns:
            The results; a chunk gone since the search (its manifest was collected) leaves none,
            nor does one only the vectors found that lacks a quoted phrase of the query (#695).
        """
        phrases = QuotedPhrases.of(text)
        wanted: dict[str, list[ChunkId]] = {}
        for entry in ranked:
            wanted.setdefault(entry.manifest_id, []).append(entry.chunk_id)
        with self.tracer.span(f"{SEARCH_ALL}.chunks", mode=mode.value):
            stored = await self.chunks.get_across(wanted)
        terms = search_terms(text)
        results = []
        for entry in ranked:
            chunk = stored.get((entry.manifest_id, entry.chunk_id))
            if chunk is None:
                continue
            if entry.hit is None and not phrases.held_by(
                chunk.chunk.heading_path, chunk.chunk.content
            ):
                continue  # the index's hits hold the phrases (SearchIndex): the vectors' are read
            hit = entry.hit or leading_hit(entry.chunk_id, entry.score, chunk.chunk.content, terms)
            hit = replace(
                hit, score=entry.score, bm25_rank=entry.bm25_rank, vector_rank=entry.vector_rank
            )
            results.append(LibrarySearchResultOut.of(scope[entry.manifest_id], chunk, hit))
        return results
