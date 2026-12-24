"""The vector backend: one namespace of an index, written to and searched."""

from collections import Counter
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from pinecone import AsyncIndex, AsyncPinecone

from exactdocs.retrieval.adapters.driven.pinecone_index._errors import answering
from exactdocs.retrieval.adapters.driven.pinecone_index._options import PineconeOptions
from exactdocs.retrieval.adapters.driven.pinecone_index._queries import Filter, tag_conditions
from exactdocs.retrieval.adapters.driven.pinecone_index._rows import (
    Sparse,
    parse_record_id,
    record_id,
    unit_vector,
    version_prefix,
)
from exactdocs.retrieval.constants._vector_databases import (
    PINECONE_API_URL,
    PINECONE_BACKEND,
    PINECONE_DELETE_BATCH,
    PINECONE_FETCH_BATCH,
    PINECONE_HYBRID_METRIC,
    PINECONE_LIST_PAGE,
    PINECONE_MAX_TOP_K,
    PINECONE_METRICS,
    PINECONE_UPSERT_BATCH,
)
from exactdocs.retrieval.errors import IndexBackendUnavailableError
from exactdocs.retrieval.models import (
    BackendNeighbour,
    ChunkId,
    EmbeddingSpace,
    EmbeddingSpaceId,
    HeldVersion,
    IndexedManifest,
    IndexEntry,
    TagFilter,
)


@dataclass(slots=True, kw_only=True)  # conventions: allow-mutable-dataclass -- opened at start
class PineconeVectorBackend:
    """Implements ``ports.driven.VectorBackend`` on one namespace of a Pinecone index."""

    options: PineconeOptions
    """The checked options."""
    name: str = PINECONE_BACKEND
    """The registered name."""
    _client: AsyncPinecone | None = field(default=None, init=False)
    """The control-plane client, from ``open``."""
    _index: AsyncIndex | None = field(default=None, init=False)
    """The index's data-plane client, from ``open``."""
    _dimension: int = field(default=0, init=False)
    """The index's dimension, read at ``open``."""

    async def open(self) -> None:
        """Connect to the index and check it can hold ExactDocs' vectors.

        Raises:
            IndexBackendUnavailableError: Pinecone does not answer, refuses the key, or the
                index is not a dense ``cosine`` / ``dotproduct`` one (``dotproduct`` with
                ``hybrid``).
        """
        try:
            self._dimension = await self._connect()
        except IndexBackendUnavailableError:
            await self.close()  # what was opened before the failure
            raise

    async def _connect(self) -> int:
        """Open the clients and read the index's dimension and metric.

        Returns:
            The index's dimension.

        Raises:
            IndexBackendUnavailableError: The index has no dense vectors or another metric.
        """
        options = self.options
        with answering(self.name):
            network = options.network
            # One proxy for the client: the index's host decides (the API's when only the
            # index's name is given and its host is looked up there).
            where = options.host or PINECONE_API_URL
            self._client = AsyncPinecone(
                api_key=options.api_key,
                timeout=options.timeout,
                proxy_url=network.proxy_for(where),
                ssl_ca_certs=network.ca_bundle,
            )
            self._index = (
                await self._client.index(host=options.host)
                if options.host
                else await self._client.index(name=options.index or "")
            )
            stats = await self._index.describe_index_stats()
        if not stats.dimension:
            raise IndexBackendUnavailableError(self.name, "the index holds no dense vectors")
        metric = (stats.metric or "").lower()
        wanted = {PINECONE_HYBRID_METRIC} if options.hybrid else PINECONE_METRICS
        if metric and metric not in wanted:
            reason = f"the index's metric is {metric}; it must be {' or '.join(sorted(wanted))}"
            raise IndexBackendUnavailableError(self.name, reason)
        return stats.dimension

    async def close(self) -> None:
        """Close the clients (each is closed even if the other fails)."""
        index, client, self._index, self._client = self._index, self._client, None, None
        try:
            if index is not None:
                await index.close()
        finally:
            if client is not None:
                await client.close()

    async def put(
        self, space: EmbeddingSpace, manifest: IndexedManifest, entries: Sequence[IndexEntry]
    ) -> None:
        """Upsert the entries' vectors, with their version, library, space and tags.

        Args:
            space: The space.
            manifest: The version.
            entries: Some of its entries, each with a vector.
        """
        index = self._open()
        self._check_dimensions(space)
        vectors = [self._record(space, manifest, e) for e in entries if e.vector is not None]
        with answering(self.name):
            for start in range(0, len(vectors), PINECONE_UPSERT_BATCH):
                await index.upsert(
                    vectors=vectors[start : start + PINECONE_UPSERT_BATCH],
                    namespace=self.options.namespace,
                    show_progress=False,
                )

    async def remove(
        self, space_id: EmbeddingSpaceId, manifest_id: str, chunk_ids: Collection[ChunkId]
    ) -> None:
        """Delete some entries of a version in a space, by ID.

        Args:
            space_id: The space.
            manifest_id: The version.
            chunk_ids: The chunks.
        """
        await self._delete_ids([record_id(manifest_id, space_id, c) for c in chunk_ids])

    async def delete(self, manifest_ids: Collection[str]) -> None:
        """Delete every vector of these versions, listing each one's ID prefix.

        Args:
            manifest_ids: The versions.
        """
        for manifest_id in manifest_ids:
            await self._delete_ids(await self._ids(version_prefix(manifest_id)))

    async def drop_space(self, space_id: EmbeddingSpaceId) -> None:
        """Delete every vector of a space (lists the namespace: a space is dropped seldom).

        Args:
            space_id: The space.
        """
        doomed = [
            vector_id
            for vector_id in await self._ids(None)
            if (parsed := parse_record_id(vector_id)) is not None and parsed[1] == space_id
        ]
        await self._delete_ids(doomed)

    async def held(self, space_id: EmbeddingSpaceId, library: str | None) -> Sequence[HeldVersion]:
        """Count the space's vectors per version, listing the namespace's IDs.

        Args:
            space_id: The space.
            library: Only this library's, if given.

        Returns:
            One per version held, by manifest ID.
        """
        counts: Counter[str] = Counter()
        first: dict[str, str] = {}
        for vector_id in await self._ids(None):
            parsed = parse_record_id(vector_id)
            if parsed is not None and parsed[1] == space_id:
                counts[parsed[0]] += 1
                first.setdefault(parsed[0], vector_id)
        libraries = await self._libraries(first)
        return [
            HeldVersion(manifest_id=m, library=libraries[m], entries=counts[m])
            for m in sorted(counts)
            if m in libraries and (library is None or libraries[m] == library)
        ]

    async def nearest(
        self,
        space: EmbeddingSpace,
        manifest_ids: Sequence[str],
        query: Sequence[float],
        tag_filter: TagFilter,
        limit: int,
    ) -> Sequence[BackendNeighbour]:
        """Ask Pinecone for the versions' vectors nearest to the query, in the space.

        Args:
            space: The space.
            manifest_ids: The versions searched.
            query: The query's vector.
            tag_filter: Which chunks may be returned.
            limit: How many hits at most.

        Returns:
            The nearest entries, nearest first; ties by chunk ID, then manifest ID.
        """
        if not manifest_ids or limit <= 0 or space.spec.dimensions > self._open_dimension():
            return []
        matches = await self._query(
            space.id, manifest_ids, tag_filter, limit, unit_vector(query, self._dimension), None
        )
        hits = [
            BackendNeighbour(manifest_id=m, chunk_id=c, distance=min(2.0, max(0.0, 1.0 - score)))
            for m, c, score in matches
        ]
        hits.sort(key=lambda h: (h.distance, h.chunk_id, h.manifest_id))
        return hits[:limit]

    def _record(
        self, space: EmbeddingSpace, manifest: IndexedManifest, entry: IndexEntry
    ) -> dict[str, Any]:
        """Make the record Pinecone stores for an entry.

        Args:
            space: The space.
            manifest: The entry's version.
            entry: The entry, with its vector.

        Returns:
            Its ID, unit vector (padded) and metadata.
        """
        metadata: dict[str, Any] = {
            "manifest": manifest.manifest_id,
            "library": manifest.library,
            "space": int(space.id),
        }
        if entry.tags:
            metadata["tags"] = list(entry.tags)
        return {
            "id": record_id(manifest.manifest_id, space.id, entry.chunk_id),
            "values": unit_vector(entry.vector or (), self._dimension),
            "metadata": metadata,
        }

    async def _query(
        self,
        space_id: EmbeddingSpaceId,
        manifest_ids: Sequence[str],
        tag_filter: TagFilter,
        limit: int,
        vector: list[float],
        sparse: Sparse | None,
    ) -> list[tuple[str, ChunkId, float]]:
        """Run one query in the space, filtered to the versions and tags.

        Args:
            space_id: The space.
            manifest_ids: The versions searched.
            tag_filter: Which chunks may be returned.
            limit: How many matches at most.
            vector: The dense query vector (unit length, padded).
            sparse: The sparse query vector, for a hybrid query.

        Returns:
            Each match's manifest ID, chunk ID and score, as Pinecone ranked them.
        """
        index = self._open()
        conditions: list[Filter] = [
            {"space": {"$eq": int(space_id)}},
            {"manifest": {"$in": list(dict.fromkeys(manifest_ids))}},
            *tag_conditions(tag_filter),
        ]
        with answering(self.name):
            response = await index.query(
                top_k=min(limit, PINECONE_MAX_TOP_K),
                vector=vector,
                sparse_vector=sparse,
                namespace=self.options.namespace,
                filter={"$and": conditions},
            )
        wanted = set(manifest_ids)
        found: list[tuple[str, ChunkId, float]] = []
        for match in response.matches:
            parsed = parse_record_id(match.id)
            if parsed is not None and parsed[1] == space_id and parsed[0] in wanted:
                found.append((parsed[0], parsed[2], float(match.score or 0.0)))
        return found

    async def _ids(self, prefix: str | None) -> list[str]:
        """List the namespace's vector IDs with a prefix, every page.

        Args:
            prefix: The prefix; every ID when ``None``.

        Returns:
            The IDs.
        """
        index = self._open()
        ids: list[str] = []
        token: str | None = None
        with answering(self.name):
            while True:
                page = await index.list_paginated(
                    prefix=prefix,
                    limit=PINECONE_LIST_PAGE,
                    pagination_token=token,
                    namespace=self.options.namespace,
                )
                ids += [item.id for item in page.vectors if item.id]
                token = page.pagination.next if page.pagination else None
                if not token:
                    return ids

    async def _delete_ids(self, ids: Sequence[str]) -> None:
        """Delete vectors by ID (unknown ones are ignored).

        Args:
            ids: The IDs.
        """
        index = self._open()
        with answering(self.name):
            for start in range(0, len(ids), PINECONE_DELETE_BATCH):
                await index.delete(
                    ids=list(ids[start : start + PINECONE_DELETE_BATCH]),
                    namespace=self.options.namespace,
                )

    async def _libraries(self, vector_ids: Mapping[str, str]) -> dict[str, str]:
        """Read each version's library from the metadata of one of its vectors.

        Args:
            vector_ids: One vector ID per manifest ID.

        Returns:
            The library of each version whose vector was found, by manifest ID.
        """
        index = self._open()
        by_id = {v: m for m, v in vector_ids.items()}
        ids = list(by_id)
        libraries: dict[str, str] = {}
        with answering(self.name):
            for start in range(0, len(ids), PINECONE_FETCH_BATCH):
                fetched = await index.fetch(
                    ids=ids[start : start + PINECONE_FETCH_BATCH], namespace=self.options.namespace
                )
                for vector_id, vector in fetched.vectors.items():
                    library = (vector.metadata or {}).get("library")
                    if vector_id in by_id and isinstance(library, str):
                        libraries[by_id[vector_id]] = library
        return libraries

    def _check_dimensions(self, space: EmbeddingSpace) -> None:
        """Refuse a space whose vectors the index cannot hold.

        Args:
            space: The space.

        Raises:
            IndexBackendUnavailableError: The model has more dimensions than the index.
        """
        if space.spec.dimensions > self._open_dimension():
            reason = (
                f"the index holds {self._dimension}-dimension vectors, the embedding model "
                f"{space.spec.model!r} makes {space.spec.dimensions}: use an index of at least "
                f"{space.spec.dimensions} dimensions"
            )
            raise IndexBackendUnavailableError(self.name, reason)

    def _open(self) -> AsyncIndex:
        """Return the index's client.

        Returns:
            The data-plane client.

        Raises:
            IndexBackendUnavailableError: ``open`` was not called, or failed.
        """
        if self._index is None:
            raise IndexBackendUnavailableError(self.name, "not connected")
        return self._index

    def _open_dimension(self) -> int:
        """Return the index's dimension.

        Returns:
            The dimension ``open`` read.
        """
        self._open()
        return self._dimension
