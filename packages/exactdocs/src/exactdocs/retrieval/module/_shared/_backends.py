"""The indexes the use cases see once the external backends (#352) are wrapped around them."""

from dataclasses import dataclass
from typing import Self

from exactdocs.retrieval.module._inputs import IndexStores
from exactdocs.retrieval.ports.driven import (
    ChunkRepository,
    NativeHybrid,
    NativeRerank,
    SearchIndex,
    SearchIndexMaintenance,
    VectorIndex,
)
from exactdocs.retrieval.use_cases import ExternalIndexes, ExternalSearchIndex, ExternalVectorIndex


@dataclass(frozen=True, slots=True, kw_only=True)
class Backends:
    """The indexes the use cases see once the external backends (#352) are wrapped around."""

    chunks: ChunkRepository
    """The stored chunks."""
    search: SearchIndex
    """The full-text index: the backend's when one is configured."""
    maintenance: SearchIndexMaintenance
    """Reads and rebuilds it."""
    vectors: VectorIndex | None
    """The vector store: searched through the backend when one is configured."""
    external: ExternalIndexes
    """Keeps the backends in step (it does nothing without one)."""
    native: NativeHybrid | None
    """The vector backend, when it ranks hybrid searches by itself."""
    reranks: NativeRerank | None = None
    """The vector backend, when it also reranks its hybrid answers itself (#473)."""

    @property
    def mirror(self) -> ExternalIndexes | None:
        """``external`` when a backend is configured, for the use cases that write to it."""
        return self.external if self.external.kinds else None

    @classmethod
    def build(cls, stores: IndexStores) -> Self:
        """Put the external backends in front of the database's indexes.

        Args:
            stores: The database's chunks and indexes, and the external backends, if any.

        Returns:
            The indexes the use cases see.

        Raises:
            TypeError: ``vector_backend`` without ``vectors`` and ``stored_vectors``.
        """
        chunks, search, maintenance = stores.chunks, stores.search, stores.maintenance
        vectors, vector_backend = stores.vectors, stores.vector_backend
        if vector_backend is not None and (vectors is None or stores.stored_vectors is None):
            message = "vector_backend needs the database's vector store: vectors and stored_vectors"
            raise TypeError(message)
        external = ExternalIndexes(
            chunks=chunks,
            search=stores.search_backend,
            vectors=vector_backend,
            store=vectors,
            stored=stores.stored_vectors,
            retry_seconds=stores.external_retry_seconds,
        )
        if stores.search_backend is not None:
            search = maintenance = ExternalSearchIndex(
                backend=stores.search_backend,
                chunks=chunks,
                local=search,
                maintenance=maintenance,
                mirror=external,
            )
        if vector_backend is not None and vectors is not None:
            vectors = ExternalVectorIndex(
                store=vectors, backend=vector_backend, chunks=chunks, mirror=external
            )
        return cls(
            chunks=chunks,
            search=search,
            maintenance=maintenance,
            vectors=vectors,
            external=external,
            native=vector_backend if isinstance(vector_backend, NativeHybrid) else None,
            reranks=(
                vector_backend
                if isinstance(vector_backend, NativeHybrid)
                and isinstance(vector_backend, NativeRerank)
                else None
            ),
        )
