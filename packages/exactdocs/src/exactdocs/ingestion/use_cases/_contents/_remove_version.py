"""Remove one version of a library."""

from dataclasses import dataclass

from exactdocs.ingestion.dtos import RemovalResult, RemoveVersionCommand
from exactdocs.ingestion.models import Access
from exactdocs.ingestion.ports.driven import AccessPolicy, ChunkIndex, JobRepository, Removals
from exactdocs.ingestion.ports.driving import EnqueueJob
from exactdocs.ingestion.use_cases._access import require_role
from exactdocs.ingestion.use_cases._contents._collection import queue_collection
from exactdocs.ingestion.use_cases._contents._forget import forget_chunks
from exactdocs.ingestion.use_cases._contents._refusal import refuse_while_importing


@dataclass(frozen=True, slots=True, kw_only=True)
class RemoveVersionUseCase:
    """Implements ``ports.driving.RemoveVersion``."""

    jobs: JobRepository
    """Where jobs are stored."""
    removals: Removals
    """Removes the version from the catalog."""
    index: ChunkIndex
    """Where the version's chunks are removed."""
    enqueue_job: EnqueueJob
    """Queues the collection."""
    access: AccessPolicy
    """Decides what the caller may do with the library."""

    async def __call__(self, command: RemoveVersionCommand) -> RemovalResult:
        """Refuse during an import of the version, remove it from the catalog, then clean up.

        Args:
            command: The library and the version.

        Returns:
            What was removed, the default version now and the collection job.
        """
        await require_role(self.access, command.library, Access.ADMINISTER)
        library = command.library.lower()  # library IDs are stored lower-case
        await refuse_while_importing(self.jobs, library, command.ref)
        removed = await self.removals.remove_version(library, command.ref)
        await self.jobs.delete_for(library, command.ref)  # its history is not a state any more
        await forget_chunks(self.index, removed)
        return RemovalResult(
            library=removed.library,
            ref=removed.ref,
            default_version=removed.default_ref,
            collection_job_id=await queue_collection(self.jobs, self.enqueue_job, removed),
        )
