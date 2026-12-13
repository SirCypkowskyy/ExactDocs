"""Ingestion's driven ports that retrieval serves."""

from dataclasses import dataclass
from typing import Self

from exactdocs.bootstrap.bridges import (
    RetrievalChunkIndex,
    RetrievalCollector,
    RetrievalGuidancePolicy,
    RetrievalVersionEmbedder,
)
from exactdocs.retrieval import RetrievalModule


@dataclass(frozen=True, slots=True, kw_only=True)
class RetrievalForIngestion:
    """What ingestion asks retrieval: one bridge per driven port, named as ingestion names it."""

    index: RetrievalChunkIndex
    """Indexes, retags and removes the chunks of a manifest."""
    guidance: RetrievalGuidancePolicy
    """Tells whether a library serves its repository's guidance."""
    embedder: RetrievalVersionEmbedder
    """Plans and runs the embedding of a version."""
    collector: RetrievalCollector
    """Collects the chunks no manifest refers to."""

    @classmethod
    def of(cls, retrieval: RetrievalModule) -> Self:
        """Connect each bridge to the retrieval use cases it calls.

        Args:
            retrieval: The retrieval domain.

        Returns:
            The bridges.
        """
        return cls(
            index=RetrievalChunkIndex(
                index_manifest=retrieval.index_manifest,
                get_chunk_sets=retrieval.get_chunk_sets,
                discard_pending_chunks=retrieval.discard_pending_chunks,
                remove_chunks=retrieval.remove_chunks,
                retag_articles=retrieval.retag_articles,
            ),
            guidance=RetrievalGuidancePolicy(get_library_retrieval=retrieval.get_library_retrieval),
            embedder=RetrievalVersionEmbedder(
                plan_embedding=retrieval.plan_embedding,
                embed_batch_of=retrieval.embed_batch,
                finish_embedding=retrieval.finish_embedding,
                list_unembedded_versions=retrieval.list_unembedded_versions,
            ),
            collector=RetrievalCollector(collect_chunks=retrieval.collect_chunks),
        )
