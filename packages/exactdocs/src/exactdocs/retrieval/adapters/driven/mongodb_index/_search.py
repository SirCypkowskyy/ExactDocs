"""The search backend: BM25 over one collection."""

import secrets
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass

from exactdocs.retrieval.adapters.driven.mongodb_index._connection import MongoIndex
from exactdocs.retrieval.adapters.driven.mongodb_index._documents import (
    accept_index,
    entry_document,
    search_definition,
    text_fields,
)
from exactdocs.retrieval.adapters.driven.mongodb_index._queries import any_word
from exactdocs.retrieval.constants._search_servers import MONGODB_SEARCH_INDEX
from exactdocs.retrieval.models import (
    BackendHit,
    HeldVersion,
    IndexedManifest,
    IndexEntry,
    TagFilter,
    TextQuery,
)


@dataclass(slots=True, kw_only=True)  # conventions: allow-mutable-dataclass -- holds its client
class MongoSearchBackend(MongoIndex):
    """Implements ``ports.driven.SearchBackend`` over Atlas Search: BM25 on weighted fields."""

    async def put(self, manifest: IndexedManifest, entries: Sequence[IndexEntry]) -> None:
        """Add or replace the entries' documents, and wait until the search index returns them.

        Args:
            manifest: The version.
            entries: Some of its entries.
        """
        del manifest  # every entry names its manifest
        if not entries:
            return
        wanted = {MONGODB_SEARCH_INDEX: ("search", search_definition())}
        await self._ensure(self.collection, wanted, accept_index)
        write_id = secrets.token_hex(8)
        documents = {
            (e.manifest_id, e.chunk_id): entry_document(e, write_id) | text_fields(e)
            for e in entries
        }
        await self._write(self.collection, list(documents.values()))
        marked = {"equals": {"path": "write_id", "value": write_id}}

        async def returned() -> bool:
            """Tell whether the search index returns every document written.

            Returns:
                True when it does.
            """
            return await self._text_count(self.collection, marked) >= len(documents)

        await self._until(returned, f"the search index of {self.collection!r}")

    async def delete(self, manifest_ids: Collection[str]) -> None:
        """Delete every document of these versions, and wait until the index has none of them.

        Args:
            manifest_ids: The versions.
        """
        if not manifest_ids:
            return
        ids = sorted(manifest_ids)
        await self._delete(self.collection, {"manifest_id": {"$in": ids}})
        theirs = {"in": {"path": "manifest_id", "value": ids}}

        async def gone() -> bool:
            """Tell whether the search index returns none of them.

            Returns:
                True when it returns none.
            """
            return await self._text_count(self.collection, theirs) == 0

        await self._until(gone, f"the search index of {self.collection!r}")

    async def held(self, library: str | None) -> Sequence[HeldVersion]:
        """Count the documents per version.

        Args:
            library: Only this library's, if given.

        Returns:
            One per version held.
        """
        return await self._held(self.collection, library)

    async def search(
        self, manifest_ids: Sequence[str], query: TextQuery, tag_filter: TagFilter, limit: int
    ) -> Sequence[BackendHit]:
        """Rank the versions' matching documents with BM25, filtered in MongoDB before ranking.

        Args:
            manifest_ids: The versions searched.
            query: The query and its terms.
            tag_filter: Which tags a chunk's article must carry.
            limit: The most hits.

        Returns:
            The hits, best first; ties by chunk ID, then manifest ID.
        """
        return await self._search(self.collection, manifest_ids, query.terms, tag_filter, limit)

    async def count(
        self, manifest_ids: Sequence[str], query: TextQuery, tag_filter: TagFilter
    ) -> Mapping[str, int]:
        """Count the matching documents of each version.

        Args:
            manifest_ids: The versions searched.
            query: The query and its terms.
            tag_filter: Which tags a chunk's article must carry.

        Returns:
            How many entries match, by manifest ID; zeros left out.
        """
        if not manifest_ids or not query.terms:
            return {}
        stage = {"index": MONGODB_SEARCH_INDEX} | any_word(manifest_ids, query.terms, tag_filter)
        group = {"_id": "$manifest_id", "n": {"$sum": 1}}
        rows = await self._aggregate(self.collection, [{"$search": stage}, {"$group": group}])
        return {str(r["_id"]): n for r in rows if (n := int(r["n"]))}
