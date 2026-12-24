"""The spaces of the vector backend: an index each, made, written to and dropped."""

import re
import secrets
from collections.abc import Collection, Sequence
from dataclasses import dataclass

from exactdocs.retrieval.adapters.driven.azure_search_index._filters import any_of
from exactdocs.retrieval.adapters.driven.azure_search_index._rows import (
    document_key,
    entry_document,
)
from exactdocs.retrieval.adapters.driven.azure_search_index._service import Service
from exactdocs.retrieval.constants._search_servers import (
    AZURE_SEARCH_SPACE,
    AZURE_SEARCH_VECTOR_FIELD,
)
from exactdocs.retrieval.errors import IndexBackendUnavailableError
from exactdocs.retrieval.models import (
    ChunkId,
    EmbeddingSpace,
    EmbeddingSpaceId,
    HeldVersion,
    IndexedManifest,
    IndexEntry,
    VectorMetric,
    as_float32,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class AzureVectorSpaces:
    """What ``AzureVectorBackend`` keeps in the spaces' indexes, and how it writes it."""

    service: Service
    """The clients."""
    words: bool = False
    """Whether the documents carry the words too (``hybrid``)."""
    exact: bool = False
    """``vector_search = "exact"``: every vector of the asked versions, not HNSW."""
    semantic: str | None = None
    """``semantic_configuration`` (#473): the documents also carry their headings and text as
    plain text, and the spaces' indexes this semantic configuration over them."""

    @property
    def name(self) -> str:
        """The registered name (``azure_search``)."""
        return self.service.name

    def space_index(self, space_id: EmbeddingSpaceId) -> str:
        """Return the index of a space.

        Args:
            space_id: The space.

        Returns:
            ``<index>-space<id>``.
        """
        return f"{self.service.connection.index}{AZURE_SEARCH_SPACE}{int(space_id)}"

    async def open(self) -> None:
        """Connect and check the service answers (it lists its indexes).

        ``IndexBackendUnavailableError`` when the service does not answer or refuses the
        credentials.
        """
        self.service.open()
        await self.service.index_names()

    async def close(self) -> None:
        """Release the clients."""
        await self.service.close()

    async def put(
        self, space: EmbeddingSpace, manifest: IndexedManifest, entries: Sequence[IndexEntry]
    ) -> None:
        """Add or replace the entries' documents in the space's index; made when missing.

        Args:
            space: The space.
            manifest: The version.
            entries: Some of its entries, each with a vector.

        Raises:
            IndexBackendUnavailableError: The space's metric is not cosine, its index has another
                schema (other dimensions), or the service did not take the entries.
        """
        del manifest  # every entry names its manifest
        if space.spec.metric is not VectorMetric.COSINE:
            message = f"the {space.spec.metric} metric is not supported (cosine only)"
            raise IndexBackendUnavailableError(self.name, message)
        with_vectors = [e for e in entries if e.vector is not None]
        if not with_vectors:
            return
        index = self.space_index(space.id)
        await self.service.ensure(index, space.spec.dimensions, self.semantic)
        write_id = secrets.token_hex(8)
        semantic = self.semantic is not None
        documents = {
            (e.manifest_id, e.chunk_id): entry_document(
                e, write_id, words=self.words, semantic=semantic
            )
            | {AZURE_SEARCH_VECTOR_FIELD: list(as_float32(e.vector or ()))}
            for e in with_vectors
        }
        await self.service.write(index, list(documents.values()), write_id)

    async def remove(
        self, space_id: EmbeddingSpaceId, manifest_id: str, chunk_ids: Collection[ChunkId]
    ) -> None:
        """Delete some entries of a version in a space.

        Args:
            space_id: The space.
            manifest_id: The version.
            chunk_ids: The chunks.
        """
        if chunk_ids:
            keys = [document_key(manifest_id, chunk_id) for chunk_id in chunk_ids]
            await self.service.delete_keys(self.space_index(space_id), keys)

    async def delete(self, manifest_ids: Collection[str]) -> None:
        """Delete the versions' documents in every space's index.

        Args:
            manifest_ids: The versions.
        """
        if not manifest_ids:
            return
        where = any_of("manifest_id", manifest_ids)
        for index in await self._spaces():
            await self.service.delete_where(index, where)

    async def drop_space(self, space_id: EmbeddingSpaceId) -> None:
        """Delete a space's index; a no-op for an unknown space.

        Args:
            space_id: The space.
        """
        await self.service.drop(self.space_index(space_id))

    async def held(self, space_id: EmbeddingSpaceId, library: str | None) -> Sequence[HeldVersion]:
        """List the versions the space's index holds.

        Args:
            space_id: The space.
            library: Only this library's, if given.

        Returns:
            One per version held; empty for an unknown space.
        """
        return await self.service.held(self.space_index(space_id), library)

    async def _spaces(self) -> list[str]:
        """Return the spaces' indexes of this ``index`` option.

        Returns:
            Their names.
        """
        pattern = re.compile(re.escape(self.service.connection.index + AZURE_SEARCH_SPACE) + r"\d+")
        return sorted(n for n in await self.service.index_names() if pattern.fullmatch(n))
