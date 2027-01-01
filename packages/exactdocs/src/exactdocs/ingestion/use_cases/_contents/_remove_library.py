"""Remove a library and everything it owns."""

from dataclasses import dataclass

from exactdocs.ingestion.dtos import RemovalResult, RemoveLibraryCommand
from exactdocs.ingestion.models import Access
from exactdocs.ingestion.ports.driven import (
    AccessPolicy,
    AutoSyncStore,
    ChunkIndex,
    CredentialVault,
    JobRepository,
    LibraryLocks,
    Removals,
    ScheduleSwitch,
    WebhookDeliveries,
    WebhookSecrets,
)
from exactdocs.ingestion.ports.driving import EnqueueJob
from exactdocs.ingestion.use_cases._access import require_role
from exactdocs.ingestion.use_cases._contents._collection import queue_collection
from exactdocs.ingestion.use_cases._contents._forget import forget_chunks
from exactdocs.ingestion.use_cases._contents._refusal import refuse_while_importing
from exactdocs.ingestion.use_cases._scheduling._settings._need import switch_to_need


@dataclass(frozen=True, slots=True, kw_only=True)
class RemoveLibraryUseCase:
    """Implements ``ports.driving.RemoveLibrary``."""

    jobs: JobRepository
    """Where jobs are stored."""
    removals: Removals
    """Removes the library from the catalog."""
    index: ChunkIndex
    """Where the library's chunks are removed."""
    enqueue_job: EnqueueJob
    """Queues the collection."""
    vault: CredentialVault
    """Where the library's credential is forgotten."""
    schedules: AutoSyncStore
    """Where the library's schedule is forgotten."""
    switch: ScheduleSwitch
    """Turns the tick off once no library has a schedule."""
    webhooks: WebhookSecrets
    """Where the library's webhook secret is forgotten."""
    deliveries: WebhookDeliveries
    """Where the library's webhook deliveries are forgotten."""
    access: AccessPolicy
    """Decides what the caller may do with the library."""
    locks: LibraryLocks
    """Shared with what stores a credential, so none is stored for a library that is gone."""

    async def __call__(self, command: RemoveLibraryCommand) -> RemovalResult:
        """Refuse during any import of the library, remove it from the catalog, then clean up.

        Args:
            command: The library.

        Returns:
            What was removed and the collection job.
        """
        await require_role(self.access, command.library, Access.OWN)
        library = command.library.lower()
        async with self.locks.of(library):
            await refuse_while_importing(self.jobs, library, None)
            removed = await self.removals.remove_library(library)
            await self.jobs.delete_for(library)
            await self.vault.delete(library)  # the removed library's token or key goes with it
        await self.schedules.delete(library)  # and its scheduled check
        await self.webhooks.delete(library)  # and its webhook secret
        await self.deliveries.delete_for(library)
        await switch_to_need(self.schedules, self.switch)
        await forget_chunks(self.index, removed)
        return RemovalResult(
            library=removed.library,
            ref=None,
            default_version=None,
            collection_job_id=await queue_collection(self.jobs, self.enqueue_job, removed),
        )
