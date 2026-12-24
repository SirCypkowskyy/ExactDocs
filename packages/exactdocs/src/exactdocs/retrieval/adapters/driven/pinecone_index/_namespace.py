"""The vectors the namespace holds: listed, counted per version, and deleted by ID."""

from collections import Counter
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass

from exactdocs.retrieval.adapters.driven.pinecone_index._connection import PineconeConnection
from exactdocs.retrieval.adapters.driven.pinecone_index._errors import answering
from exactdocs.retrieval.adapters.driven.pinecone_index._rows import (
    parse_record_id,
    record_id,
    version_prefix,
)
from exactdocs.retrieval.constants._vector_databases import (
    PINECONE_DELETE_BATCH,
    PINECONE_FETCH_BATCH,
    PINECONE_LIST_PAGE,
)
from exactdocs.retrieval.models import (
    ChunkId,
    EmbeddingSpaceId,
    HeldVersion,
)


@dataclass(slots=True, kw_only=True)  # conventions: allow-mutable-dataclass -- opened at start
class PineconeNamespace(PineconeConnection):
    """What ``PineconeVectorBackend`` does with the vectors its namespace already holds."""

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
