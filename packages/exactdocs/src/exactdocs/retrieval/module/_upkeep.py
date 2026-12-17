"""The use cases that keep the chunks and indexes in step with the catalog."""

from dataclasses import dataclass
from typing import Self

from exactdocs.retrieval.module._inputs import CatalogReads
from exactdocs.retrieval.module._shared import Foundation
from exactdocs.retrieval.ports.driving import (
    CheckExternalIndexes,
    CollectChunks,
    DiscardPendingChunks,
    GetChunkSets,
    GetSearchIndexState,
    IndexManifest,
    PruneHypotheses,
    RebuildExternalIndexes,
    RebuildSearchIndex,
    RemoveChunks,
    RetagArticles,
)
from exactdocs.retrieval.use_cases import (
    CheckExternalIndexesUseCase,
    CollectChunksUseCase,
    DiscardPendingChunksUseCase,
    GetChunkSetsUseCase,
    GetSearchIndexStateUseCase,
    IndexManifestUseCase,
    RebuildExternalIndexesUseCase,
    RebuildSearchIndexUseCase,
    RemoveChunksUseCase,
    RetagArticlesUseCase,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class ChunkUpkeep:
    """Indexing, collecting and rebuilding, the ports of ``RetrievalModule`` with the same names."""

    index_manifest: IndexManifest
    """Stores the chunks of a manifest ingestion made."""
    get_chunk_sets: GetChunkSets
    """The stored chunk sets of blobs, so ingestion does not chunk them again."""
    discard_pending_chunks: DiscardPendingChunks
    """Deletes the chunk rows of manifests the catalog holds as pending."""
    collect_chunks: CollectChunks
    """Collects chunk rows of manifests the catalog no longer knows, and unused chunk sets."""
    remove_chunks: RemoveChunks
    """Deletes the chunk rows of manifests the catalog deleted."""
    retag_articles: RetagArticles
    """Copies articles' current tags onto their chunk rows."""
    prune_hypotheses: PruneHypotheses
    """Deletes HyDE's cached answers past their TTL or of models no longer configured."""
    get_search_index_state: GetSearchIndexState
    """The full-text index's format, and whether a rebuild would change it."""
    rebuild_search_index: RebuildSearchIndex
    """Rebuilds the full-text index in the current format."""
    check_external_indexes: CheckExternalIndexes
    """Compares the external search and vector backends with the stored chunks (#352)."""
    rebuild_external_indexes: RebuildExternalIndexes
    """Writes the stored chunks and vectors to the external backends again (#352)."""

    @classmethod
    def build(cls, *, catalog: CatalogReads, shared: Foundation) -> Self:
        """Build the upkeep use cases. Removing a manifest forgets its cached answers too.

        Args:
            catalog: Which manifests the catalog holds as active or pending.
            shared: The indexes, the external backends and the answer caches.

        Returns:
            The use cases.
        """
        backends, caches, clock = shared.backends, shared.caches, shared.clock
        chunks, maintenance, mirror = backends.chunks, backends.maintenance, backends.mirror
        hypotheses = caches.prune.hypotheses
        return cls(
            index_manifest=IndexManifestUseCase(
                chunks=chunks, search=backends.search, clock=clock, external=mirror
            ),
            get_chunk_sets=GetChunkSetsUseCase(chunks=chunks),
            discard_pending_chunks=DiscardPendingChunksUseCase(
                manifests=catalog.manifests,
                chunks=chunks,
                clock=clock,
                hypotheses=hypotheses,
                answers=caches.answers,
                external=mirror,
            ),
            collect_chunks=CollectChunksUseCase(
                manifests=catalog.manifests,
                chunks=chunks,
                clock=clock,
                hypotheses=hypotheses,
                answers=caches.answers,
                external=mirror,
                prune=caches.prune,
            ),
            remove_chunks=RemoveChunksUseCase(
                manifests=catalog.manifests,
                chunks=chunks,
                hypotheses=hypotheses,
                answers=caches.answers,
                external=mirror,
            ),
            retag_articles=RetagArticlesUseCase(chunks=chunks, external=mirror),
            prune_hypotheses=caches.prune,
            get_search_index_state=GetSearchIndexStateUseCase(maintenance=maintenance),
            rebuild_search_index=RebuildSearchIndexUseCase(maintenance=maintenance),
            check_external_indexes=CheckExternalIndexesUseCase(external=backends.external),
            rebuild_external_indexes=RebuildExternalIndexesUseCase(external=backends.external),
        )
