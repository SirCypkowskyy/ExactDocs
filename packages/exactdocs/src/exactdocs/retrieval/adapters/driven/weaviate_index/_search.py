"""The search backend: Weaviate's BM25."""

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass

from weaviate.classes.data import DataObject
from weaviate.classes.query import Filter, MetadataQuery

from exactdocs.retrieval.adapters.driven.weaviate_index._collections import WeaviateCollections
from exactdocs.retrieval.adapters.driven.weaviate_index._objects import (
    object_id,
    properties_of,
    ranked_hits,
)
from exactdocs.retrieval.adapters.driven.weaviate_index._queries import (
    boosted,
    matching,
    search_filter,
)
from exactdocs.retrieval.constants._search_servers import (
    WEAVIATE_RETURNED,
    WEAVIATE_SEARCH_SUFFIX,
    WEAVIATE_TIE_MARGIN,
)
from exactdocs.retrieval.models import (
    BackendHit,
    HeldVersion,
    IndexedManifest,
    IndexEntry,
    TagFilter,
    TextQuery,
)


@dataclass(slots=True, kw_only=True)  # conventions: allow-mutable-dataclass -- holds its client
class WeaviateSearchBackend(WeaviateCollections):
    """Implements ``ports.driven.SearchBackend`` over Weaviate's BM25 (one collection)."""

    @property
    def _collection(self) -> str:
        """The search index's collection."""
        return self._named(WEAVIATE_SEARCH_SUFFIX)

    async def put(self, manifest: IndexedManifest, entries: Sequence[IndexEntry]) -> None:
        """Add or replace the entries' objects (the collection is created when missing).

        Args:
            manifest: The version.
            entries: Some of its entries.
        """
        del manifest  # every entry names its manifest
        if not entries:
            return
        await self._ensure(self._collection, None)
        await self._insert(
            self._collection,
            [
                DataObject(properties=properties_of(e), uuid=object_id(e.manifest_id, e.chunk_id))
                for e in entries
            ],
        )

    async def delete(self, manifest_ids: Collection[str]) -> None:
        """Delete every object of these versions.

        Args:
            manifest_ids: The versions.
        """
        if manifest_ids and await self._exists(self._collection):
            where = Filter.by_property("manifest_id").contains_any(list(manifest_ids))
            await self._delete(self._collection, where)

    async def held(self, library: str | None) -> Sequence[HeldVersion]:
        """Count the objects per version (an aggregate grouped by library and manifest).

        Args:
            library: Only this library's, if given.

        Returns:
            One per version held.
        """
        return await self._held(self._collection, library)

    async def search(
        self, manifest_ids: Sequence[str], query: TextQuery, tag_filter: TagFilter, limit: int
    ) -> Sequence[BackendHit]:
        """Rank the versions' objects with Weaviate's BM25 (headings boosted), best first.

        Args:
            manifest_ids: The versions searched.
            query: The query and its terms (matched as alternatives).
            tag_filter: Which tags a chunk's article must carry.
            limit: The most hits.

        Returns:
            The hits, best first; ties by chunk ID, then manifest ID.
        """
        if not manifest_ids or not query.terms or limit < 1:
            return []
        found = await self._query(
            self._collection,
            lambda handle: handle.query.bm25(
                " ".join(query.terms),
                query_properties=boosted(),
                filters=search_filter(manifest_ids, tag_filter),
                limit=limit + WEAVIATE_TIE_MARGIN,
                return_metadata=MetadataQuery(score=True),
                return_properties=list(WEAVIATE_RETURNED),
            ),
            None,
        )
        return [] if found is None else ranked_hits(found.objects, set(manifest_ids), limit)

    async def count(
        self, manifest_ids: Sequence[str], query: TextQuery, tag_filter: TagFilter
    ) -> Mapping[str, int]:
        """Count the objects of each version any term occurs in (an aggregate, uncapped).

        Args:
            manifest_ids: The versions searched.
            query: The query and its terms.
            tag_filter: Which tags a chunk's article must carry.

        Returns:
            How many objects match, by manifest ID; zeros left out.
        """
        if not manifest_ids or not query.terms or not await self._exists(self._collection):
            return {}
        where = search_filter(manifest_ids, tag_filter) & matching(query.terms)
        return await self._groups(self._collection, where, "manifest_id", len(manifest_ids))
