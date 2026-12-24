"""The search backend: BM25 on the words."""

import secrets
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass

from exactdocs.retrieval.adapters.driven.azure_search_index._filters import any_of, version_filter
from exactdocs.retrieval.adapters.driven.azure_search_index._hits import ranked_hits
from exactdocs.retrieval.adapters.driven.azure_search_index._rows import entry_document
from exactdocs.retrieval.adapters.driven.azure_search_index._service import Query, Service
from exactdocs.retrieval.models import (
    BackendHit,
    HeldVersion,
    IndexedManifest,
    IndexEntry,
    TagFilter,
    TextQuery,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class AzureSearchBackend:
    """Implements ``ports.driven.SearchBackend`` on Azure AI Search (BM25 on the words)."""

    service: Service
    """The clients."""

    @property
    def name(self) -> str:
        """The registered name (``azure_search``)."""
        return self.service.name

    @property
    def index(self) -> str:
        """The search index."""
        return self.service.connection.index

    async def open(self) -> None:
        """Connect, and create the search index when missing (or refuse another schema).

        ``IndexBackendUnavailableError`` when the service does not answer or refuses the
        credentials, or the index has another schema.
        """
        self.service.open()
        await self.service.ensure(self.index, None)

    async def close(self) -> None:
        """Release the clients."""
        await self.service.close()

    async def put(self, manifest: IndexedManifest, entries: Sequence[IndexEntry]) -> None:
        """Add or replace the entries' documents; returns once the index counts them.

        Args:
            manifest: The version.
            entries: Some of its entries.
        """
        del manifest  # every entry names its manifest
        if not entries:
            return
        await self.service.ensure(self.index, None)
        write_id = secrets.token_hex(8)
        documents = {
            (e.manifest_id, e.chunk_id): entry_document(e, write_id, words=True) for e in entries
        }
        await self.service.write(self.index, list(documents.values()), write_id)

    async def delete(self, manifest_ids: Collection[str]) -> None:
        """Delete every document of these versions.

        Args:
            manifest_ids: The versions.
        """
        if manifest_ids:
            await self.service.delete_where(self.index, any_of("manifest_id", manifest_ids))

    async def held(self, library: str | None) -> Sequence[HeldVersion]:
        """List the versions the index holds, by facets on ``library`` and ``manifest_id``.

        Args:
            library: Only this library's, if given.

        Returns:
            One per version held.
        """
        return await self.service.held(self.index, library)

    async def search(
        self, manifest_ids: Sequence[str], query: TextQuery, tag_filter: TagFilter, limit: int
    ) -> Sequence[BackendHit]:
        """Rank the versions' documents with BM25 on the weighted words.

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
        answer = await self.service.search(
            self.index,
            Query(
                where=version_filter(manifest_ids, tag_filter),
                terms=query.terms,
                order_by=("search.score() desc", "chunk_id asc", "manifest_id asc"),
                top=limit,
            ),
        )
        return ranked_hits(answer.rows, limit)

    async def count(
        self, manifest_ids: Sequence[str], query: TextQuery, tag_filter: TagFilter
    ) -> Mapping[str, int]:
        """Count the matching documents of each version (a facet on ``manifest_id``).

        Args:
            manifest_ids: The versions searched.
            query: The query and its terms.
            tag_filter: Which tags a chunk's article must carry.

        Returns:
            How many match, by manifest ID; zeros left out.
        """
        if not manifest_ids or not query.terms:
            return {}
        counted = await self.service.facets(
            self.index,
            # As many values as versions asked: every shard returns all of them, so exact counts.
            f"manifest_id,count:{len(set(manifest_ids))}",
            Query(where=version_filter(manifest_ids, tag_filter), terms=query.terms),
        )
        return dict(counted)
