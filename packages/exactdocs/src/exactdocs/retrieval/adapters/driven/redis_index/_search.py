"""The search backend: BM25 over the full-text index."""

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass

from exactdocs.retrieval.adapters.driven.redis_index._connection import RedisIndex
from exactdocs.retrieval.adapters.driven.redis_index._hashes import (
    accept_index,
    index_schema,
    tag_fields,
    text_fields,
)
from exactdocs.retrieval.adapters.driven.redis_index._queries import (
    any_of,
    any_word,
    version_filter,
)
from exactdocs.retrieval.adapters.driven.redis_index._replies import reply_rows
from exactdocs.retrieval.constants._search_servers import REDIS_SCORER
from exactdocs.retrieval.models import (
    BackendHit,
    ChunkId,
    HeldVersion,
    IndexedManifest,
    IndexEntry,
    TagFilter,
    TextQuery,
)


@dataclass(slots=True, kw_only=True)  # conventions: allow-mutable-dataclass -- holds its client
class RedisSearchBackend(RedisIndex):
    """Implements ``ports.driven.SearchBackend`` over the Query Engine: BM25 on weighted fields."""

    @property
    def index(self) -> str:
        """The full-text index: ``<prefix>:search``."""
        return f"{self.prefix}:search"

    async def put(self, manifest: IndexedManifest, entries: Sequence[IndexEntry]) -> None:
        """Add or replace the entries' hashes (the index is created when missing).

        Args:
            manifest: The version.
            entries: Some of its entries.
        """
        del manifest  # every entry names its manifest
        if not entries:
            return
        await self._ensure(self.index, index_schema(text=True), accept_index)
        await self._write(
            [
                (f"{self.index}:{e.manifest_id}:{e.chunk_id}", tag_fields(e) | text_fields(e))
                for e in entries
            ]
        )

    async def delete(self, manifest_ids: Collection[str]) -> None:
        """Delete every hash of these versions.

        Args:
            manifest_ids: The versions.
        """
        if manifest_ids:
            await self._delete_where(self.index, any_of("manifest_id", manifest_ids))

    async def held(self, library: str | None) -> Sequence[HeldVersion]:
        """Count the hashes per version.

        Args:
            library: Only this library's, if given.

        Returns:
            One per version held.
        """
        return await self._held(self.index, library)

    async def search(
        self, manifest_ids: Sequence[str], query: TextQuery, tag_filter: TagFilter, limit: int
    ) -> Sequence[BackendHit]:
        """Rank the versions' matching hashes with BM25, filtered in Redis before ranking.

        Args:
            manifest_ids: The versions searched.
            query: The query and its terms.
            tag_filter: Which tags a chunk's article must carry.
            limit: The most hits.

        Returns:
            The hits, best first; ties by chunk ID, then manifest ID.
        """
        if not manifest_ids or not query.terms or limit < 1:
            return []
        where = f"{version_filter(manifest_ids, tag_filter)} {any_word(query.terms)}"
        order = ["@__score", "DESC", "@chunk_id", "ASC", "@manifest_id", "ASC"]
        ranked = ["SCORER", REDIS_SCORER, "ADDSCORES", "SORTBY", len(order), *order, "MAX", limit]
        loaded = ["LOAD", 2, "@manifest_id", "@chunk_id"]
        reply = await self._query(
            "FT.AGGREGATE", self.index, where, *ranked, *loaded, *self._limits()
        )
        return [
            BackendHit(
                manifest_id=row["manifest_id"],
                chunk_id=ChunkId(row["chunk_id"]),
                score=float(row["__score"]),
            )
            for row in reply_rows(reply)
        ]

    async def count(
        self, manifest_ids: Sequence[str], query: TextQuery, tag_filter: TagFilter
    ) -> Mapping[str, int]:
        """Count the matching hashes of each version.

        Args:
            manifest_ids: The versions searched.
            query: The query and its terms.
            tag_filter: Which tags a chunk's article must carry.

        Returns:
            How many entries match, by manifest ID; zeros left out.
        """
        if not manifest_ids or not query.terms:
            return {}
        where = f"{version_filter(manifest_ids, tag_filter)} {any_word(query.terms)}"
        group = ["GROUPBY", 1, "@manifest_id", "REDUCE", "COUNT", 0, "AS", "n"]
        reply = await self._query("FT.AGGREGATE", self.index, where, *group, *self._limits())
        return {row["manifest_id"]: n for row in reply_rows(reply) if (n := int(row.get("n", 0)))}
