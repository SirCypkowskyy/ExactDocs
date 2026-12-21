"""Full-text search on an external backend, checked against the stored chunks."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace

from exactdocs.retrieval.constants._external import EXTERNAL_HIT_MARGIN
from exactdocs.retrieval.constants._queries import PHRASE_POOL
from exactdocs.retrieval.models import (
    ChunkId,
    ChunkSet,
    ManifestHit,
    QuotedPhrases,
    RebuiltIndex,
    SearchEngine,
    SearchHit,
    SearchIndexState,
    TagFilter,
    TextQuery,
    search_terms,
)
from exactdocs.retrieval.ports.driven import (
    ChunkRepository,
    SearchBackend,
    SearchIndex,
    SearchIndexMaintenance,
)
from exactdocs.retrieval.use_cases._external._indexes import ExternalIndexes
from exactdocs.retrieval.use_cases._external._upkeep import ExternalUpkeep
from exactdocs.retrieval.use_cases._results import leading_hit


@dataclass(frozen=True, slots=True, kw_only=True)
class ExternalSearchIndex:
    """Implements ``ports.driven.SearchIndex`` and ``SearchIndexMaintenance`` on a backend.

    The backend ranks; the snippets are cut from the stored chunks (``leading_hit``), and a hit
    the database no longer has (a removal the backend has not caught up with) is dropped. The
    backends match words, not phrases: a quoted phrase (#695) is checked here on the stored
    chunks (``QuotedPhrases``), on a ranking ``PHRASE_POOL`` deep; the database's own index,
    which applies phrases itself, counts the matches of a query that quotes one, and adds the
    chunks it finds when too few of that ranking hold the phrase (``search_many``). The
    database's own index is still written, so switching back needs no reindex, and its format is
    what ``exactdocs reindex`` keeps current; a rebuild also writes the backend again.
    """

    backend: SearchBackend
    """The external search backend."""
    chunks: ChunkRepository
    """The stored chunks: snippets come from them."""
    local: SearchIndex
    """The database's own full-text index, still written."""
    maintenance: SearchIndexMaintenance
    """Reads and rebuilds the database's index."""
    mirror: ExternalIndexes
    """Writes the backend again on a rebuild."""

    async def index(self, chunk_set: ChunkSet) -> None:
        """Index a stored chunk set in the database's index (the import writes the backend).

        Args:
            chunk_set: The stored chunk set.
        """
        await self.local.index(chunk_set)

    async def search(
        self, manifest_id: str, query: str, tag_filter: TagFilter, limit: int
    ) -> Sequence[SearchHit]:
        """Return at most ``limit`` chunks of this manifest, best first.

        Args:
            manifest_id: The manifest searched.
            query: The query text.
            tag_filter: Which tags a chunk's article must carry.
            limit: The most hits.

        Returns:
            The hits, best first.
        """
        return [f.hit for f in await self.search_many([manifest_id], query, tag_filter, limit)]

    async def search_many(
        self, manifest_ids: Sequence[str], query: str, tag_filter: TagFilter, limit: int
    ) -> Sequence[ManifestHit]:
        """Return at most ``limit`` chunks of any of these manifests, best first.

        Args:
            manifest_ids: The manifests searched.
            query: The query text.
            tag_filter: Which tags a chunk's article must carry.
            limit: The most hits.

        Returns:
            The hits, best first, each naming its manifest. With a quoted phrase, those of the
            backend's ``PHRASE_POOL`` best that hold it, in the backend's order. When fewer than
            ``limit`` do, the database's own index is asked too, which applies the phrase over
            every chunk with its own engine (SQLite's ignores accents, #706) and also counts
            them (``count_many``). Its chunks are added, and none of the backend's lost: when it
            finds nothing the backend did not, the backend's answer stands; when it finds every
            chunk the backend kept and more, its answer is the answer; when each found chunks
            the other did not, the backend's come first, then the database index's others, each
            scored at most the backend's last score. So
            the count can be lower than the hits when the backend holds a chunk the database's
            index misses (four dots after the phrase on SQLite).
        """
        terms = tuple(search_terms(query))
        wanted = list(dict.fromkeys(manifest_ids))
        if not terms or not wanted or limit < 1:
            return []
        phrases = QuotedPhrases.of(query)
        depth = (max(limit, PHRASE_POOL) if phrases else limit) + EXTERNAL_HIT_MARGIN
        hits = await self.backend.search(
            wanted, TextQuery(text=query, terms=terms), tag_filter, depth
        )
        allowed = set(wanted)
        hits = [h for h in hits if h.manifest_id in allowed]  # version isolation, whatever it did
        asked: dict[str, list[ChunkId]] = {}
        for hit in hits:
            asked.setdefault(hit.manifest_id, []).append(hit.chunk_id)
        stored = await self.chunks.get_across(asked)
        kept = [
            ManifestHit(
                manifest_id=h.manifest_id,
                hit=leading_hit(h.chunk_id, h.score, chunk.chunk.content, terms),
            )
            for h in hits
            if (chunk := stored.get((h.manifest_id, h.chunk_id))) is not None
            and phrases.held_by(chunk.chunk.heading_path, chunk.chunk.content)
        ][:limit]
        if not phrases or len(kept) >= limit:
            return kept
        local = await self.local.search_many(wanted, query, tag_filter, limit)
        held = {(f.manifest_id, f.hit.chunk_id) for f in kept}
        found = {(f.manifest_id, f.hit.chunk_id) for f in local}
        if found <= held:
            return kept  # nothing new: the backend's answer and ranking stand
        if held <= found:
            return local  # all the backend's and more: one ranking, the database index's
        # The database index's scores are on another scale: capped at the backend's last, so
        # the scores never rise down the list (a client sorting by score keeps the order).
        floor = kept[-1].hit.score
        extra = [
            replace(f, hit=replace(f.hit, score=min(f.hit.score, floor)))
            for f in local
            if (f.manifest_id, f.hit.chunk_id) not in held
        ]
        return [*kept, *extra][:limit]

    async def count_many(
        self, manifest_ids: Sequence[str], query: str, tag_filter: TagFilter
    ) -> Mapping[str, int]:
        """Return how many chunks of each manifest match, uncapped; zero counts are left out.

        Args:
            manifest_ids: The manifests searched.
            query: The query text.
            tag_filter: Which tags a chunk's article must carry.

        Returns:
            How many chunks match, by manifest ID: the backend's count, or the database index's
            for a query that quotes a phrase (the backend would count every chunk with a word);
            ``search_many`` can return more: chunks the backend holds and that index misses.
        """
        terms = tuple(search_terms(query))
        wanted = list(dict.fromkeys(manifest_ids))
        if not terms or not wanted:
            return {}
        if QuotedPhrases.of(query):
            return await self.local.count_many(wanted, query, tag_filter)
        counts = await self.backend.count(wanted, TextQuery(text=query, terms=terms), tag_filter)
        return {m: n for m, n in counts.items() if n and m in set(wanted)}

    async def state(self) -> SearchIndexState:
        """Report the database index's format, with the external engine as the one answering.

        Returns:
            The stored and current formats, and ``external``.
        """
        return replace(await self.maintenance.state(), engine=SearchEngine.EXTERNAL)

    async def rebuild(self) -> RebuiltIndex:
        """Rebuild the database's index, then write every version to the backend again.

        Returns:
            The database index's new format and how many chunks it holds.
        """
        rebuilt = await self.maintenance.rebuild()
        await ExternalUpkeep(indexes=self.mirror).rebuild(None, None)
        return rebuilt
