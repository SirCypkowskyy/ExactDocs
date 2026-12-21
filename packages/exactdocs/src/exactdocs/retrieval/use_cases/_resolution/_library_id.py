"""``resolve-library-id``: libraries matching a name, re-ranked by a search of their defaults."""

import asyncio
from collections.abc import Sequence
from dataclasses import dataclass, field

from exactdocs.retrieval.constants._queries import MAX_RESOLVED, QUERY_HITS_CAP
from exactdocs.retrieval.dtos import LibraryMatchOut, ResolveLibraryIdQuery, ResolveLibraryIdResult
from exactdocs.retrieval.models import (
    Candidate,
    CatalogLibrary,
    NameMatch,
    RetrievalMode,
    SearchableVersion,
    SearchHit,
    TagFilter,
    TagMatch,
)
from exactdocs.retrieval.ports.driven import (
    AccessPolicy,
    ChunkRepository,
    Libraries,
    SearchableVersions,
    SearchIndex,
    SearchTracer,
)
from exactdocs.retrieval.use_cases._name_match import name_match, rank_matches
from exactdocs.retrieval.use_cases._search_text import SearchText
from exactdocs.retrieval.use_cases._tracing import UntracedSearches


@dataclass(frozen=True, slots=True, kw_only=True)
class ResolveLibraryIdUseCase:
    """Implements ``ports.driving.ResolveLibraryId``."""

    libraries: Libraries
    """The catalog's libraries, matched by name."""
    versions: SearchableVersions
    """Resolves each match's default version."""
    search: SearchIndex
    """Counts each default version's chunks matching the query."""
    chunks: ChunkRepository
    """Counts each default version's articles and chunks."""
    tracer: SearchTracer = field(default_factory=UntracedSearches)
    """Observes the search and its stages (traces); records nothing by default."""
    access: AccessPolicy
    """Decides what the caller may do with the library."""

    async def __call__(self, query: ResolveLibraryIdQuery) -> ResolveLibraryIdResult:
        """Match the name, then let the default versions' hits for ``query`` re-rank the matches.

        Args:
            query: The library name and what the caller wants to look up.

        Returns:
            The matching libraries, best first.
        """
        # A blank name is refused (EmptySearchTextError); no query ranks by name alone, as
        # context7 does with an empty one (#573).
        name = SearchText(value=query.library_name)
        text = SearchText(value=query.query) if query.query else None
        mode = RetrievalMode.BM25.value
        with self.tracer.span(
            "resolve_library_id", mode=mode, query=text.value if text else name.value
        ):
            return await self._resolve(text, name, mode)

    async def _resolve(
        self, text: SearchText | None, name: SearchText, mode: str
    ) -> ResolveLibraryIdResult:
        """Match the names, then rank them by their hits, one span per stage.

        Args:
            text: The validated query text; ``None``: no hits are counted.
            name: The validated library name.
            mode: The retrieval mode the hits are found in.

        Returns:
            The matching libraries, best first.
        """
        with self.tracer.span("resolve_library_id.versions", mode=mode):
            named = [
                (lib, found)
                for lib in await self.libraries.all()
                if (found := name_match(name.value, lib)) is not None
            ]
            # Pre-order by name only, so the cut keeps the best names; hits re-rank within it.
            named.sort(key=lambda m: (m[1], m[0].id))
            allowed = await self.access.readable([lib.id for lib, _ in named])
            named = [(lib, found) for lib, found in named if lib.id.casefold() in allowed]
            readable = await self._readable(named)
        with self.tracer.span("resolve_library_id.rank", mode=mode):
            hits = await asyncio.gather(
                *(
                    self.search.search(
                        version.manifest_id,
                        text.value,
                        TagFilter(tags=(), match=TagMatch.ANY),
                        QUERY_HITS_CAP,
                    )
                    if text is not None
                    else self._no_hits()
                    for _, _, version in readable
                )
            )
        ranked = rank_matches(
            [
                Candidate(library=lib, match=found, hits=len(h))
                for (lib, found, _), h in zip(readable, hits, strict=True)
            ]
        )
        manifests = {lib.id: version.manifest_id for lib, _, version in readable}
        with self.tracer.span("resolve_library_id.chunks", mode=mode):
            counts = await asyncio.gather(
                *(self.chunks.counts(manifests[c.library.id]) for c in ranked)
            )
        return ResolveLibraryIdResult(
            matches=[
                LibraryMatchOut.from_candidate(c, n.articles, n.chunks)
                for c, n in zip(ranked, counts, strict=True)
            ]
        )

    async def _readable(
        self, named: Sequence[tuple[CatalogLibrary, NameMatch]]
    ) -> list[tuple[CatalogLibrary, NameMatch, SearchableVersion]]:
        """Take the best names that have a readable default version, ``MAX_RESOLVED`` at most.

        Libraries with nothing imported are dropped before the cut, so they cost no slot.

        Args:
            named: The libraries whose name matched, best name first.

        Returns:
            Each kept library with its match and default version.
        """
        found: list[tuple[CatalogLibrary, NameMatch, SearchableVersion]] = []
        for start in range(0, len(named), MAX_RESOLVED):
            batch = named[start : start + MAX_RESOLVED]
            versions = await asyncio.gather(*(self.versions.find(lib.id, None) for lib, _ in batch))
            found += [(lib, m, v) for (lib, m), v in zip(batch, versions, strict=True) if v]
            if len(found) >= MAX_RESOLVED:
                break
        return found[:MAX_RESOLVED]

    @staticmethod
    async def _no_hits() -> Sequence[SearchHit]:
        """Stand in for a search not made: a ``resolve-library-id`` without a query counts no hits.

        Returns:
            No hits.
        """
        return ()
