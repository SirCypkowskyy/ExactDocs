"""Where retrieval keeps chunks, the full-text index and vectors, and the external backends."""

from dataclasses import dataclass

from exactdocs.retrieval.constants._external import EXTERNAL_WRITE_RETRY_SECONDS
from exactdocs.retrieval.ports.driven import (
    ChunkRepository,
    SearchBackend,
    SearchIndex,
    SearchIndexMaintenance,
    StoredVectors,
    VectorBackend,
    VectorIndex,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class IndexStores:
    """The stores a search reads and an import writes, before the external backends wrap them."""

    chunks: ChunkRepository
    """Stores chunk sets and the chunk rows of each manifest."""
    search: SearchIndex
    """The full-text index."""
    maintenance: SearchIndexMaintenance
    """Reads and rebuilds the full-text index's format."""
    vectors: VectorIndex | None = None
    """The vector store; no hybrid mode runs without it."""
    stored_vectors: StoredVectors | None = None
    """Reads ``vectors``' stored vectors back; needed with ``vector_backend``."""
    search_backend: SearchBackend | None = None
    """An external full-text backend (#352): it answers searches, and the imports, removals and
    re-tags keep it in step; ``search`` (the database's index) is still written."""
    vector_backend: VectorBackend | None = None
    """An external vector backend (#352): it answers the vector searches of ``vectors``' spaces,
    which keep every vector; a ``NativeHybrid`` one also ranks ``hybrid`` by itself, and a
    ``NativeRerank`` one reranks it too when the search asks for reranking."""
    external_retry_seconds: float = EXTERNAL_WRITE_RETRY_SECONDS
    """The first wait before a write a backend did not take is tried again (tests: none)."""
