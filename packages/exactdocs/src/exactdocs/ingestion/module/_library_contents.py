"""Removing versions and libraries, and tagging articles: what a library serves changes."""

from dataclasses import dataclass
from typing import Self

from exactdocs.ingestion.module._absent._fallbacks import Fallbacks
from exactdocs.ingestion.module._absent._stores._no_manual_tags import NoManualTags
from exactdocs.ingestion.ports.driven import (
    AccessPolicy,
    ChunkIndex,
    JobRepository,
    LibraryLocks,
    ManualTagStore,
    Removals,
)
from exactdocs.ingestion.ports.driving import EnqueueJob, RemoveLibrary, RemoveVersion, TagArticle
from exactdocs.ingestion.use_cases import (
    RemoveLibraryUseCase,
    RemoveVersionUseCase,
    TagArticleUseCase,
    TagLocks,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class LibraryContents:
    """The ports that remove what a library serves, or tag it."""

    remove_version: RemoveVersion
    """Removes a version, and queues the job that frees its content."""
    remove_library: RemoveLibrary
    """Removes a library and its versions, and queues the job that frees their content."""
    tag_article: TagArticle
    """Sets the manual tags of an article path for every version of its library."""

    @classmethod
    def build(
        cls,
        *,
        jobs: JobRepository,
        removals: Removals,
        index: ChunkIndex,
        enqueue_job: EnqueueJob,
        fallbacks: Fallbacks,
        access: AccessPolicy,
        manual_tags: ManualTagStore | None,
        tag_locks: LibraryLocks | None,
    ) -> Self:
        """Build the ports.

        Args:
            jobs: Where jobs are stored.
            removals: Removes versions and libraries from the catalog.
            index: Where chunks are stored and searched.
            enqueue_job: Queues the collection that frees the content.
            fallbacks: The shared adapters a removed library is forgotten from.
            access: Library roles.
            manual_tags: Where manual tags are kept; None: no library can be tagged.
            tag_locks: The locks ``import_job`` got, so tagging and activation take turns.

        Returns:
            The ports.
        """
        return cls(
            remove_version=RemoveVersionUseCase(
                jobs=jobs, removals=removals, index=index, enqueue_job=enqueue_job, access=access
            ),
            remove_library=RemoveLibraryUseCase(
                jobs=jobs,
                removals=removals,
                index=index,
                enqueue_job=enqueue_job,
                vault=fallbacks.vault,
                schedules=fallbacks.schedules,
                switch=fallbacks.switch,
                webhooks=fallbacks.webhooks,
                deliveries=fallbacks.deliveries,
                locks=fallbacks.library_locks,
                access=access,
            ),
            tag_article=TagArticleUseCase(
                tags=manual_tags or NoManualTags(),
                index=index,
                locks=tag_locks or TagLocks(),
                access=access,
            ),
        )
