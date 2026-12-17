"""Compose driving ports that need more than one domain."""

from dataclasses import dataclass
from typing import Self

from sqlalchemy.ext.asyncio import AsyncEngine

from exactdocs.bootstrap.operations.embedding import SaveProviderThenEmbed
from exactdocs.bootstrap.operations.library_filters import ListLibrariesByAi, ListLibrariesBySync
from exactdocs.bootstrap.operations.repo_guidance import SetRetrievalThenReprocess
from exactdocs.bootstrap.operations.version_counts import ListVersionsWithChunks
from exactdocs.catalog import CatalogModule
from exactdocs.catalog.ports.driving import ListLibraries, ListVersions
from exactdocs.ingestion import IngestionModule
from exactdocs.retrieval import RetrievalModule
from exactdocs.retrieval.adapters.driven.sqlite import SqliteLibraryModes
from exactdocs.retrieval.ports.driving import SaveProvider, SetLibraryRetrieval


@dataclass(frozen=True, slots=True, kw_only=True)
class LibraryOperations:
    """Catalog reads and retrieval settings that also need ingestion or index state."""

    list_libraries: ListLibraries
    """Catalog's ``list_libraries`` with the ``ai_enabled`` filter resolved from retrieval and
    ``sync_state`` from ingestion."""
    list_versions: ListVersions
    """Catalog's ``list_versions`` with each version's chunk counts from retrieval (#513)."""
    save_provider: SaveProvider
    """Retrieval's ``save_provider``, then the embedding queued when the embedding role's profile
    changed (REST ``/ai/providers``)."""
    set_library_retrieval: SetLibraryRetrieval
    """Retrieval's ``set_library_retrieval``, then a ``reprocess`` queued when the library's repo
    guidance was turned on (REST ``/libraries/{owner}/{repo}/retrieval``)."""

    @classmethod
    def build(
        cls,
        engine: AsyncEngine,
        *,
        catalog: CatalogModule,
        retrieval: RetrievalModule,
        ingestion: IngestionModule,
    ) -> Self:
        """Wrap domain operations with filters, counts and follow-up jobs.

        Args:
            engine: Holds the library mode settings.
            catalog: Lists libraries and versions.
            retrieval: Counts chunks and saves model and library settings.
            ingestion: Supplies sync state and queues work after a settings change.

        Returns:
            The operations exposed by the server.
        """
        return cls(
            list_libraries=ListLibrariesBySync(
                list_libraries=ListLibrariesByAi(
                    list_libraries=catalog.list_libraries,
                    settings=SqliteLibraryModes(engine=engine),
                ),
                in_sync_states=ingestion.list_libraries_in_sync_states,
            ),
            list_versions=ListVersionsWithChunks(
                list_versions=catalog.list_versions,
                count_version_chunks=retrieval.count_version_chunks,
            ),
            save_provider=SaveProviderThenEmbed(
                save_provider=retrieval.administration.save_provider,
                queue_embedding=ingestion.queue_embedding,
            ),
            set_library_retrieval=SetRetrievalThenReprocess(
                get_library_retrieval=retrieval.get_library_retrieval,
                set_library_retrieval=retrieval.set_library_retrieval,
                enqueue_job=ingestion.enqueue_job,
            ),
        )
