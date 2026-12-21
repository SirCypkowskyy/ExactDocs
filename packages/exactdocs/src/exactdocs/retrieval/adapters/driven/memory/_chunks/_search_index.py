"""The reference search index: a term-count score over the in-memory chunks."""

import sys
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

from exactdocs.retrieval.adapters.driven.memory._chunks._hits import hit
from exactdocs.retrieval.adapters.driven.memory._chunks._repository import InMemoryChunkRepository
from exactdocs.retrieval.constants._indexes import MEMORY_FORMAT
from exactdocs.retrieval.models import (
    ChunkSet,
    ChunkSetKey,
    ManifestHit,
    QuotedPhrases,
    RebuiltIndex,
    SearchEngine,
    SearchHit,
    SearchIndexState,
    TagFilter,
    identifier_tokens,
    search_terms,
)


@dataclass(slots=True, kw_only=True)  # conventions: allow-mutable-dataclass -- index format
class InMemorySearchIndex:
    """Reference ``ports.driven.SearchIndex``: a term-count score, not BM25.

    A chunk matches any of the query's terms and holds every quoted phrase (``QuotedPhrases``).

    It reads the chunk rows of the repository it is built on, so it forgets a chunk set when the
    repository does, as the SQLite index does. Headings weigh ten times the body.

    It scores the whole heading path alike; it does not model the SQLite index's own-heading versus
    ancestors weighting. The ranking suite (`docker`) is what every engine must satisfy.
    """

    chunks: InMemoryChunkRepository
    """The repository whose chunk rows and sets are searched."""
    indexed: set[ChunkSetKey] = field(default_factory=set)
    """The chunk sets indexed so far."""
    stored_format: int = MEMORY_FORMAT
    """Set it lower to stand for an index from an older build."""

    async def index(self, chunk_set: ChunkSet) -> None:
        """Remember the set; the text itself is read from the repository.

        Args:
            chunk_set: The stored chunk set.
        """
        self.indexed.add(chunk_set.key)

    async def search(
        self, manifest_id: str, query: str, tag_filter: TagFilter, limit: int
    ) -> Sequence[SearchHit]:
        """Return this manifest's best matches, ties broken by chunk ID.

        Args:
            manifest_id: The manifest searched.
            query: The query text.
            tag_filter: Which tags a chunk's article must carry.
            limit: The most hits.

        Returns:
            The hits, best first.
        """
        terms = search_terms(query)
        phrases = QuotedPhrases.of(query)
        hits: list[SearchHit] = []
        for row in self.chunks.rows.get(manifest_id, {}).values():
            if row.chunk_set not in self.indexed or row.chunk_set not in self.chunks.chunk_sets:
                continue
            if not tag_filter.keeps(row.tags):
                continue
            chunk = self.chunks.chunk_sets[row.chunk_set].chunks[row.position]
            heading = Counter(identifier_tokens(" ".join(chunk.heading_path)).split())
            body = Counter(identifier_tokens(chunk.content).split())
            score = sum(10 * heading[t] + body[t] for t in terms)
            if score and phrases.held_by(chunk.heading_path, chunk.content):
                hits.append(hit(row.chunk_id, float(score), chunk.content, terms))
        hits.sort(key=lambda h: (-h.score, h.chunk_id))
        return hits[:limit]

    async def search_many(
        self, manifest_ids: Sequence[str], query: str, tag_filter: TagFilter, limit: int
    ) -> Sequence[ManifestHit]:
        """Return the best matches of any of the manifests.

        Scores are term counts, heading matches weighted 10x, as in ``search``.

        Args:
            manifest_ids: The manifests searched.
            query: The query text.
            tag_filter: Which tags a chunk's article must carry.
            limit: The most hits.

        Returns:
            The hits, best first, each naming its manifest.
        """
        found = [
            ManifestHit(manifest_id=m, hit=h)
            for m in dict.fromkeys(manifest_ids)
            for h in await self.search(m, query, tag_filter, limit)
        ]
        found.sort(key=lambda f: (-f.hit.score, f.hit.chunk_id, f.manifest_id))
        return found[:limit]

    async def state(self) -> SearchIndexState:
        """Return the format the index was "built" in and the current one.

        Returns:
            The stored and current formats and the engine.
        """
        return SearchIndexState(
            stored_format=self.stored_format,
            current_format=MEMORY_FORMAT,
            engine=SearchEngine.MEMORY,
        )

    async def rebuild(self) -> RebuiltIndex:
        """Index every stored chunk set again (one step: nothing can search in between).

        Returns:
            The new index's format and how many chunks it holds.
        """
        self.indexed.clear()
        self.indexed.update(self.chunks.chunk_sets)
        self.stored_format = MEMORY_FORMAT
        entries = sum(len(s.chunks) for s in self.chunks.chunk_sets.values())
        return RebuiltIndex(format=MEMORY_FORMAT, entries=entries)

    async def count_many(
        self, manifest_ids: Sequence[str], query: str, tag_filter: TagFilter
    ) -> Mapping[str, int]:
        """Return how many chunks of each manifest match (reference only: it scores every chunk).

        Args:
            manifest_ids: The manifests searched.
            query: The query text.
            tag_filter: Which tags a chunk's article must carry.

        Returns:
            How many chunks match, by manifest ID.
        """
        counts = {
            m: len(await self.search(m, query, tag_filter, sys.maxsize))
            for m in dict.fromkeys(manifest_ids)
        }
        return {m: n for m, n in counts.items() if n}
