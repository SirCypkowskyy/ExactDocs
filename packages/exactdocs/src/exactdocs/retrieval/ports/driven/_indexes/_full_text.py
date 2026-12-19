"""The database's full-text index and the rebuild that keeps it in step with the chunks."""

from collections.abc import Mapping, Sequence
from typing import Protocol

from exactdocs.retrieval.models import (
    ChunkSet,
    ManifestHit,
    RebuiltIndex,
    SearchHit,
    SearchIndexState,
    TagFilter,
)


class SearchIndex(Protocol):
    """Full-text (BM25) search over stored chunk sets; SQLite FTS5, ParadeDB, PostgreSQL.

    Every engine behaves the same: see ``tests/retrieval/test_search_index.py``. The index holds
    one entry per chunk of a chunk set, so a set shared by several manifests is indexed once.
    Which chunks a search may return is decided by the manifest's chunk rows, not by the index.
    Entries die with their chunk rows: when ``ChunkRepository.remove`` deletes a chunk set its
    index entries go in the same step, so discard and collect need no call here.
    """

    async def index(self, chunk_set: ChunkSet) -> None:
        """Index a chunk set that ``ChunkRepository.add`` stored. Idempotent; indexes only gaps.

        Args:
            chunk_set: The stored chunk set.
        """
        ...

    async def search(
        self, manifest_id: str, query: str, tag_filter: TagFilter, limit: int
    ) -> Sequence[SearchHit]:
        """Return at most ``limit`` chunks of this manifest, best first.

        ``query`` is plain text: ``NEAR``, ``*`` and ``(`` are ordinary characters, never syntax.
        Its words are alternatives (see ``identifier_tokens``) that rank the hits; a phrase it
        quotes (``quoted_phrases``) narrows them: a hit holds every phrase in its heading, path or
        text, as ``QuotedPhrases`` reads them (#695; on an external backend ``ExternalSearchIndex``
        checks them). Snippets are verbatim text
        of the chunk with offsets from ``highlights``. ``tag_filter`` is applied
        before ranking: the best ``limit`` of the chunks that pass, not the passing part of the
        best ``limit``. An unknown manifest or a query without words gives no hits.

        Args:
            manifest_id: The manifest searched.
            query: The query text.
            tag_filter: Which tags a chunk's article must carry.
            limit: The most hits.

        Returns:
            The hits, best first.
        """
        ...

    async def search_many(
        self, manifest_ids: Sequence[str], query: str, tag_filter: TagFilter, limit: int
    ) -> Sequence[ManifestHit]:
        """Return at most ``limit`` chunks of any of these manifests, best first, in one search.

        Same rules as ``search``. Scores are comparable across manifests: the statistics are
        global over the stored chunks, never per manifest. A chunk set shared by two manifests
        is a hit for each (they are different library versions), with the same score.

        Args:
            manifest_ids: The manifests searched.
            query: The query text.
            tag_filter: Which tags a chunk's article must carry.
            limit: The most hits.

        Returns:
            The hits, best first, each naming its manifest.
        """
        ...

    async def count_many(
        self, manifest_ids: Sequence[str], query: str, tag_filter: TagFilter
    ) -> Mapping[str, int]:
        """Return how many chunks of each manifest match, uncapped; zero counts are left out.

        Args:
            manifest_ids: The manifests searched.
            query: The query text.
            tag_filter: Which tags a chunk's article must carry.

        Returns:
            How many chunks match, by manifest ID.
        """
        ...


class SearchIndexMaintenance(Protocol):
    """Rebuilds the search index from the stored chunks, without stopping search.

    The new index is built beside the one that answers and replaces it in one step, so a search
    sees either the old index or the new one, never a half-built one. Chunks indexed or removed
    while it builds are in the new one too.
    """

    async def state(self) -> SearchIndexState:
        """Return the stored index's format and the one this build writes.

        Returns:
            The stored and current formats and the engine.
        """
        ...

    async def rebuild(self) -> RebuiltIndex:
        """Build a new index of every stored chunk in the current format, then swap it in.

        Returns:
            The new index's format and how many chunks it holds.
        """
        ...
