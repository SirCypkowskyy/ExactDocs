"""The search backend: LanceDB's full-text search."""

from collections import Counter
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass

from exactdocs.retrieval.adapters.driven.lancedb_index._database import LanceDBStore
from exactdocs.retrieval.adapters.driven.lancedb_index._queries import (
    batches,
    listed,
    search_filter,
    words_match,
)
from exactdocs.retrieval.adapters.driven.lancedb_index._rows import held_in, table_rows
from exactdocs.retrieval.constants._embedded import LANCEDB_TIE_MARGIN
from exactdocs.retrieval.models import (
    BackendHit,
    ChunkId,
    HeldVersion,
    IndexedManifest,
    IndexEntry,
    TagFilter,
    TextQuery,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class LanceDBSearchBackend:
    """Implements ``ports.driven.SearchBackend`` with LanceDB's full-text search (BM25)."""

    store: LanceDBStore
    """The database."""

    @property
    def name(self) -> str:
        """The registered name."""
        return self.store.name

    async def open(self) -> None:
        """Connect and check the database answers."""
        await self.store.open()

    async def close(self) -> None:
        """Index what is pending and release the connection."""
        await self.store.close()

    async def put(self, manifest: IndexedManifest, entries: Sequence[IndexEntry]) -> None:
        """Add or replace the entries (keyed by manifest and chunk ID).

        Args:
            manifest: The version.
            entries: Some of its entries.
        """
        rows = [e for e in entries if e.manifest_id == manifest.manifest_id]
        if not rows:
            return
        name = self.store.settings.search_table
        async with self.store.writing():
            with self.store.guard():
                table = await self.store.made(name, None)
                await (
                    table.merge_insert(["manifest_id", "chunk_id"])
                    .when_matched_update_all()
                    .when_not_matched_insert_all()
                    .execute(table_rows(rows, None))
                )
            await self.store.wrote(name, len(rows))

    async def delete(self, manifest_ids: Collection[str]) -> None:
        """Delete the versions' entries.

        Args:
            manifest_ids: The versions; unknown ones are ignored.
        """
        name = self.store.settings.search_table
        async with self.store.writing():
            with self.store.guard():
                table = await self.store.table(name)
                if table is None:
                    return
                for batch in batches(manifest_ids):
                    await table.delete(f"manifest_id IN ({listed(batch)})")
            await self.store.wrote(name, 1)

    async def held(self, library: str | None) -> Sequence[HeldVersion]:
        """List the versions held, with their entry counts.

        Args:
            library: Only this library's, if given.

        Returns:
            One per version held.
        """
        with self.store.guard():
            return await held_in(self.store, self.store.settings.search_table, library)

    async def search(
        self, manifest_ids: Sequence[str], query: TextQuery, tag_filter: TagFilter, limit: int
    ) -> Sequence[BackendHit]:
        """Rank the versions' entries by BM25, the heading weighing most.

        Args:
            manifest_ids: The versions searched.
            query: The query and its terms.
            tag_filter: Which tags a chunk's article must carry.
            limit: The most hits.

        Returns:
            The hits, best first; ties by chunk ID, then manifest ID.
        """
        if not manifest_ids or not query.terms or limit <= 0:
            return []
        with self.store.guard():
            table = await self.store.table(self.store.settings.search_table)
            if table is None:
                return []
            rows = await (
                table.query()
                .nearest_to_text(words_match(query))
                .where(search_filter(manifest_ids, tag_filter))
                .select(["manifest_id", "chunk_id", "_score"])
                .limit(limit + LANCEDB_TIE_MARGIN)
                .to_list()
            )
        hits = [
            BackendHit(
                manifest_id=row["manifest_id"],
                chunk_id=ChunkId(row["chunk_id"]),
                score=float(row["_score"]),
            )
            for row in rows
        ]
        hits.sort(key=lambda h: (-h.score, h.chunk_id, h.manifest_id))
        return hits[:limit]

    async def count(
        self, manifest_ids: Sequence[str], query: TextQuery, tag_filter: TagFilter
    ) -> Mapping[str, int]:
        """Count the matching entries of each version.

        Args:
            manifest_ids: The versions searched.
            query: The query and its terms.
            tag_filter: Which tags a chunk's article must carry.

        Returns:
            How many entries match, by manifest ID; zeros left out.
        """
        if not manifest_ids or not query.terms:
            return {}
        with self.store.guard():
            table = await self.store.table(self.store.settings.search_table)
            if table is None:
                return {}
            where = search_filter(manifest_ids, tag_filter)
            if not (candidates := await table.count_rows(where)):
                return {}
            rows = await (
                table.query()
                .nearest_to_text(words_match(query))
                .where(where)
                .select(["manifest_id", "_score"])
                .limit(candidates)
                .to_arrow()
            )
        return dict(Counter(rows.column("manifest_id").to_pylist()))
