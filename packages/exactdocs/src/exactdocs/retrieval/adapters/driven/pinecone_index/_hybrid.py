"""The vector backend that also answers hybrid searches, with sparse vectors."""

from collections.abc import Sequence
from typing import Any

from exactdocs.retrieval.adapters.driven.pinecone_index._rows import (
    entry_terms,
    sparse_vector,
    unit_vector,
)
from exactdocs.retrieval.adapters.driven.pinecone_index._vectors import PineconeVectorBackend
from exactdocs.retrieval.models import (
    BackendHit,
    EmbeddingSpace,
    IndexedManifest,
    IndexEntry,
    TagFilter,
    TextQuery,
)


class PineconeHybridVectorBackend(PineconeVectorBackend):
    """A ``PineconeVectorBackend`` with sparse vectors, so it implements ``NativeHybrid`` too.

    Each vector carries a sparse vector of its chunk's terms (``entry_terms``, unit length);
    ``hybrid`` sends the query's dense vector times ``hybrid_alpha`` and its terms' sparse vector
    times ``1 - hybrid_alpha`` in one query, which a ``dotproduct`` index scores as their sum.
    """

    __slots__ = ()

    def _record(
        self, space: EmbeddingSpace, manifest: IndexedManifest, entry: IndexEntry
    ) -> dict[str, Any]:
        """Make the record Pinecone stores for an entry, with its sparse vector.

        Args:
            space: The space.
            manifest: The entry's version.
            entry: The entry, with its vector.

        Returns:
            Its ID, unit vector (padded), sparse vector of its terms and metadata.
        """
        record = super()._record(space, manifest, entry)
        sparse = sparse_vector(entry_terms(entry))
        if sparse is not None:
            record["sparse_values"] = sparse
        return record

    async def hybrid(
        self,
        space: EmbeddingSpace,
        manifest_ids: Sequence[str],
        query: TextQuery,
        vector: Sequence[float],
        tag_filter: TagFilter,
        limit: int,
    ) -> Sequence[BackendHit]:
        """Rank the versions' entries by one sparse-dense query.

        Args:
            space: The space.
            manifest_ids: The versions searched.
            query: The query and its terms.
            vector: The query's vector.
            tag_filter: Which chunks may be returned.
            limit: The most hits.

        Returns:
            The hits, best first; ties by chunk ID, then manifest ID.
        """
        if not manifest_ids or limit <= 0 or space.spec.dimensions > self._open_dimension():
            return []
        alpha = self.options.hybrid_alpha
        dense = [v * alpha for v in unit_vector(vector, self._dimension)]
        sparse = sparse_vector(dict.fromkeys(query.terms, 1.0), 1.0 - alpha) if alpha < 1 else None
        matches = await self._query(space.id, manifest_ids, tag_filter, limit, dense, sparse)
        hits = [BackendHit(manifest_id=m, chunk_id=c, score=score) for m, c, score in matches]
        hits.sort(key=lambda h: (-h.score, h.chunk_id, h.manifest_id))
        return hits[:limit]
