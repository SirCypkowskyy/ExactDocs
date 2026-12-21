"""The search backend: BM25 over one index."""

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from http import HTTPMethod, HTTPStatus

from exactdocs.retrieval.adapters.driven.elastic_index._cluster import Cluster
from exactdocs.retrieval.adapters.driven.elastic_index._requests import doc_id, document, text_query
from exactdocs.retrieval.constants._search_servers import ELASTIC_PAGE, ElasticFlavour
from exactdocs.retrieval.models import (
    BackendHit,
    HeldVersion,
    IndexedManifest,
    IndexEntry,
    TagFilter,
    TextQuery,
)


@dataclass(slots=True, kw_only=True)  # conventions: allow-mutable-dataclass -- opened at start
class ElasticSearchBackend:
    """Implements ``ports.driven.SearchBackend`` on an Elasticsearch or OpenSearch index."""

    cluster: Cluster
    """The connection and options."""

    @property
    def name(self) -> ElasticFlavour:
        """The registered name (``elasticsearch`` or ``opensearch``)."""
        return self.cluster.name

    @property
    def index(self) -> str:
        """The search index's name."""
        return f"{self.cluster.options.index_prefix}-search"

    async def open(self) -> None:
        """Connect, check the cluster and create the search index when it is missing."""
        await self.cluster.open()
        await self.cluster.create_index(self.index, None)

    async def close(self) -> None:
        """Close the client."""
        await self.cluster.close()

    async def put(self, manifest: IndexedManifest, entries: Sequence[IndexEntry]) -> None:
        """Add or replace the entries (one document per version and chunk).

        Args:
            manifest: The version.
            entries: Some of its entries.
        """
        await self.cluster.bulk(
            self.index,
            [
                ({"index": {"_id": doc_id(manifest.manifest_id, e.chunk_id)}}, document(e))
                for e in entries
            ],
        )

    async def delete(self, manifest_ids: Collection[str]) -> None:
        """Delete the versions' documents.

        Args:
            manifest_ids: The versions.
        """
        ids = list(dict.fromkeys(manifest_ids))
        for start in range(0, len(ids), ELASTIC_PAGE):
            batch = ids[start : start + ELASTIC_PAGE]
            await self.cluster.delete_where(self.index, {"terms": {"manifest_id": batch}})

    async def held(self, library: str | None) -> Sequence[HeldVersion]:
        """List the versions held.

        Args:
            library: Only this library's, if given.

        Returns:
            One per version held.
        """
        return await self.cluster.held(self.index, library)

    async def search(
        self, manifest_ids: Sequence[str], query: TextQuery, tag_filter: TagFilter, limit: int
    ) -> Sequence[BackendHit]:
        """Rank the versions' documents by BM25 over the weighted text fields.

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
        body = {"size": limit, "query": text_query(manifest_ids, query, tag_filter)}
        return await self.cluster.ranked(self.index, body)

    async def count(
        self, manifest_ids: Sequence[str], query: TextQuery, tag_filter: TagFilter
    ) -> Mapping[str, int]:
        """Count the matching documents of each version.

        Args:
            manifest_ids: The versions searched.
            query: The query and its terms.
            tag_filter: Which tags a chunk's article must carry.

        Returns:
            How many documents match, by manifest ID; zeros left out.
        """
        wanted = list(dict.fromkeys(manifest_ids))
        if not wanted or not query.terms:
            return {}
        body = {
            "size": 0,
            "query": text_query(wanted, query, tag_filter),
            "aggs": {"versions": {"terms": {"field": "manifest_id", "size": len(wanted)}}},
        }
        answer = await self.cluster.send(
            HTTPMethod.POST, f"/{self.index}/_search", body=body, allow=(HTTPStatus.NOT_FOUND,)
        )
        buckets = answer.body.get("aggregations", {}).get("versions", {}).get("buckets", [])
        return {b["key"]: int(b["doc_count"]) for b in buckets if b["doc_count"]}
