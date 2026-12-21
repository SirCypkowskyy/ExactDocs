"""Import a library's new tags, and drop the ones gone, as its rules say."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import timedelta

from exactdocs.ingestion.dtos import RemoveVersionCommand
from exactdocs.ingestion.errors import ImportInProgressError, VersionImportingError
from exactdocs.ingestion.models import AutoSync, ResolvedRef, VersionOrigin, plan_auto_imports
from exactdocs.ingestion.ports.driven import JobRepository, LibrarySources
from exactdocs.ingestion.ports.driving import EnqueueJob, RemoveVersion
from exactdocs.ingestion.use_cases._busy import busy_refs
from exactdocs.ingestion.use_cases._imports._enqueue import enqueue_import
from exactdocs.ingestion.use_cases._scheduling._failed_tags import failed_tags
from exactdocs.ingestion.use_cases._scheduling._tally import Tally
from exactdocs_kernel import Clock, DomainError, NotFoundError


@dataclass(frozen=True, slots=True, kw_only=True)
class AutoImports:
    """The tag part of a scheduled check, shared with the ``push`` job of a pushed tag."""

    sources: LibrarySources
    """Where a library's versions are read."""
    jobs: JobRepository
    """Where jobs are stored."""
    clock: Clock
    """Tells the time: how long a failed tag is held back."""
    enqueue_job: EnqueueJob
    """Queues the ``auto`` imports."""
    remove_version: RemoveVersion
    """Removes the ``auto`` versions that fell out of ``keep_last``."""

    async def run(
        self, auto_sync: AutoSync, tips: Sequence[ResolvedRef], tally: Tally
    ) -> list[str]:
        """Queue the imports and the removals ``plan_auto_imports`` asks for.

        Args:
            auto_sync: The library's schedule.
            tips: The refs the remote advertises.
            tally: What was done so far; added to.

        Returns:
            What could not be queued or removed.
        """
        library = auto_sync.library
        versions = await self.sources.imported_versions(library)
        jobs = await self.jobs.list_for_library(library)  # newest first
        held = failed_tags(
            jobs,
            versions,
            now=self.clock.now(),
            interval=timedelta(minutes=auto_sync.interval_minutes),
        )
        plan = plan_auto_imports(auto_sync, tips, versions, failed=held)
        busy = busy_refs(jobs)
        errors: list[str] = []
        for tip in plan.imports:
            if tip.name in busy:
                continue
            try:
                job = await enqueue_import(self.enqueue_job, library, tip, VersionOrigin.AUTO)
            except VersionImportingError:
                continue  # queued by someone else meanwhile
            except DomainError as raised:
                errors.append(f"{tip.name!r} not queued: {raised}")
            else:
                tally.imports.append(job.id)
        for ref in plan.removals:
            try:
                await self.remove_version(RemoveVersionCommand(library=library, ref=ref))
            except ImportInProgressError, NotFoundError:
                continue  # being imported (tried at the next check), or already gone
            except DomainError as raised:
                errors.append(f"{ref!r} not removed: {raised}")
            else:
                tally.removed.append(f"{library}/{ref}")
        return errors
