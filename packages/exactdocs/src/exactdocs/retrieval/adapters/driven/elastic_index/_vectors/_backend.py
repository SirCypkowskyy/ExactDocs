"""The vector backend: one HNSW index per embedding space, and its writes."""

from collections.abc import Collection, Sequence
from dataclasses import dataclass, field
from http import HTTPMethod, HTTPStatus

from exactdocs.retrieval.adapters.driven.elastic_index._requests import (
    doc_id,
    document,
    error_reason,
)
from exactdocs.retrieval.adapters.driven.elastic_index._vectors._queries import ElasticVectorQueries
from exactdocs.retrieval.constants._search_servers import (
    ELASTIC_PAGE,
    OPENSEARCH_COMBINATION,
    OPENSEARCH_HYBRID_WEIGHTS,
    OPENSEARCH_NORMALIZATION,
)
from exactdocs.retrieval.kinds import ElasticFlavour
from exactdocs.retrieval.models import (
    ChunkId,
    EmbeddingSpace,
    EmbeddingSpaceId,
    HeldVersion,
    IndexedManifest,
    IndexEntry,
)


@dataclass(slots=True, kw_only=True)  # conventions: allow-mutable-dataclass -- opened at start
class ElasticVectorBackend(ElasticVectorQueries):
    """Implements ``ports.driven.VectorBackend`` and ``NativeHybrid``: one HNSW index per space."""

    created: set[EmbeddingSpaceId] = field(default_factory=set)
    """The spaces whose index is known to exist."""

    @property
    def name(self) -> str:
        """The cluster's registered name, as plain text: messages quote it with ``!r``."""
        return self.cluster.name.value

    async def open(self) -> None:
        """Connect and check the cluster; on OpenSearch, create the hybrid search pipeline."""
        await self.cluster.open()
        if self.cluster.flavour != ElasticFlavour.OPENSEARCH:
            return
        weights = list(OPENSEARCH_HYBRID_WEIGHTS)
        body = {
            "description": "ExactDocs hybrid search: BM25 and kNN, normalised and combined",
            "phase_results_processors": [
                {
                    "normalization-processor": {
                        "normalization": {"technique": OPENSEARCH_NORMALIZATION},
                        "combination": {
                            "technique": OPENSEARCH_COMBINATION,
                            "parameters": {"weights": weights},
                        },
                    }
                }
            ],
        }
        answer = await self.cluster.send(
            HTTPMethod.PUT,
            f"/_search/pipeline/{self.pipeline}",
            body=body,
            allow=(HTTPStatus.BAD_REQUEST, HTTPStatus.FORBIDDEN, HTTPStatus.NOT_FOUND),
        )
        if answer.status >= HTTPStatus.BAD_REQUEST:
            self._fuse_here(error_reason(answer.status, answer.body))

    async def close(self) -> None:
        """Close the client."""
        await self.cluster.close()

    async def put(
        self, space: EmbeddingSpace, manifest: IndexedManifest, entries: Sequence[IndexEntry]
    ) -> None:
        """Add or replace the entries in the space's index, created on its first put.

        Args:
            space: The space.
            manifest: The version.
            entries: Some of its entries, each with a vector.
        """
        actions = [
            ({"index": {"_id": doc_id(manifest.manifest_id, e.chunk_id)}}, document(e))
            for e in entries
            if e.vector is not None
        ]
        if not actions:
            return
        if space.id not in self.created:
            await self.cluster.create_index(self.index(space.id), space.spec.dimensions)
            self.created.add(space.id)
        await self.cluster.bulk(self.index(space.id), actions)

    async def remove(
        self, space_id: EmbeddingSpaceId, manifest_id: str, chunk_ids: Collection[ChunkId]
    ) -> None:
        """Delete some entries of a version in a space.

        Args:
            space_id: The space.
            manifest_id: The version.
            chunk_ids: The chunks.
        """
        ids = list(dict.fromkeys(chunk_ids))
        for start in range(0, len(ids), ELASTIC_PAGE):
            batch = ids[start : start + ELASTIC_PAGE]
            query = {
                "bool": {
                    "filter": [
                        {"term": {"manifest_id": manifest_id}},
                        {"terms": {"chunk_id": batch}},
                    ]
                }
            }
            await self.cluster.delete_where(self.index(space_id), query)

    async def delete(self, manifest_ids: Collection[str]) -> None:
        """Delete the versions' entries in every space.

        Args:
            manifest_ids: The versions.
        """
        ids = list(dict.fromkeys(manifest_ids))
        pattern = f"{self.cluster.options.index_prefix}-vectors-*"
        for start in range(0, len(ids), ELASTIC_PAGE):
            batch = ids[start : start + ELASTIC_PAGE]
            await self.cluster.delete_where(pattern, {"terms": {"manifest_id": batch}})

    async def drop_space(self, space_id: EmbeddingSpaceId) -> None:
        """Delete a space's index.

        Args:
            space_id: The space.
        """
        await self.cluster.send(
            HTTPMethod.DELETE, f"/{self.index(space_id)}", allow=(HTTPStatus.NOT_FOUND,)
        )
        self.created.discard(space_id)

    async def held(self, space_id: EmbeddingSpaceId, library: str | None) -> Sequence[HeldVersion]:
        """List the versions the space holds.

        Args:
            space_id: The space.
            library: Only this library's, if given.

        Returns:
            One per version held.
        """
        return await self.cluster.held(self.index(space_id), library)
