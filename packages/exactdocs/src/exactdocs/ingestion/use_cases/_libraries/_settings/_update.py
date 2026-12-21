"""Edit a library's settings and queue the jobs that apply them."""

from dataclasses import dataclass, field, replace

from exactdocs.ingestion.dtos import (
    ChunkingIn,
    EnqueueJobCommand,
    TagRuleIn,
    UpdatedLibrarySettings,
    UpdateLibrarySettingsCommand,
)
from exactdocs.ingestion.kinds import CHANGE_JOBS, JobState
from exactdocs.ingestion.models import Access, PathSelection, SettingsChange, TagRule
from exactdocs.ingestion.ports.driven import (
    AccessPolicy,
    JobRepository,
    LibraryLocks,
    LibrarySettingsStore,
    LibrarySources,
)
from exactdocs.ingestion.ports.driving import EnqueueJob
from exactdocs.ingestion.use_cases._access import require_role
from exactdocs.ingestion.use_cases._busy import busy_refs
from exactdocs.ingestion.use_cases._libraries._chunking import chunking_of
from exactdocs.ingestion.use_cases._libraries._locks import TagLocks
from exactdocs.ingestion.use_cases._libraries._settings._changes import job_changes, unhealed
from exactdocs.ingestion.use_cases._libraries._settings._saving import saving_settings


@dataclass(frozen=True, slots=True, kw_only=True)
class UpdateLibrarySettingsUseCase:
    """Implements ``ports.driving.UpdateLibrarySettings``."""

    sources: LibrarySources
    """Where a library's settings and versions are read."""
    settings: LibrarySettingsStore
    """Where the settings are stored."""
    jobs: JobRepository
    """Where jobs are stored."""
    enqueue_job: EnqueueJob
    """Queues the re-processing job."""
    locks: LibraryLocks = field(default_factory=TagLocks)
    """Its own per-library locks (not the tag locks): edits of one library take turns."""
    access: AccessPolicy
    """Decides what the caller may do with the library."""

    async def __call__(self, command: UpdateLibrarySettingsCommand) -> UpdatedLibrarySettings:
        """Validate, store, then queue the one job that re-processes every version.

        The job reads the settings and the versions when it runs, and a library's jobs run one
        at a time in queue order: an import queued or running before the edit is re-processed
        after it, one queued after it reads the new settings itself. A queued job that does at
        least what is needed (``reprocess`` > ``rechunk`` > ``retag``) is reused. If the job
        cannot be queued the old settings are put back, so a retry is not "unchanged".
        Settings equal to the stored ones queue the library's last failed re-processing again
        (``unhealed``), so a retry with the same body re-runs it; else nothing. A smaller edit
        while a wider re-processing is unhealed queues the wider one: a ``retag`` would not
        re-import the version that failed, and would hide the failure.
        Edits of one library take turns (``locks``): read, compare, store, queue and roll back
        are one step against another edit (one process serves the API).

        Args:
            command: The library and its new settings.

        Returns:
            The settings as stored, the change, the job and the versions it re-processes.
        """
        await require_role(self.access, command.library, Access.ADMINISTER)
        library = command.library.lower()
        selection = PathSelection.of(command.include_paths, command.exclude_paths)
        tag_rules = TagRule.many([(r.pattern, r.tag) for r in command.tag_rules])
        sent = chunking_of(command.chunking)
        async with self.locks.of(library):
            current = await self.sources.get(library)
            chunking = current.chunking if sent is None else sent
            updated = replace(
                current, selection=selection, tag_rules=tuple(tag_rules), chunking=chunking
            )
            async with saving_settings(self.settings, library, current, updated) as edit:
                if edit is None:
                    change, refs, job_id = await self._retry(library)
                else:
                    refs = [v.ref for v in await self.sources.imported_versions(library)]
                    jobs = await self.jobs.list_for_library(library)
                    failed = unhealed(jobs)
                    change = failed if failed and failed.reach > edit.reach else edit
                    job_id = await self._queue(library, change) if refs or busy_refs(jobs) else None
        return UpdatedLibrarySettings(
            library_id=library,
            include_paths=list(selection.include),
            exclude_paths=list(selection.exclude),
            tag_rules=[TagRuleIn(pattern=r.pattern, tag=r.tag) for r in tag_rules],
            chunking=ChunkingIn.of(chunking),
            reprocess=change,
            job_id=job_id,
            versions=refs,
        )

    async def _retry(self, library: str) -> tuple[SettingsChange | None, list[str], str | None]:
        """Queue the library's widest failed re-processing not redone since; else do nothing.

        Args:
            library: The library ID.

        Returns:
            The change, the versions' refs and the job's ID; ``None``, ``[]``, ``None`` when
            nothing failed.
        """
        change = unhealed(await self.jobs.list_for_library(library))  # newest first
        if change is None:
            return None, [], None
        refs = [v.ref for v in await self.sources.imported_versions(library)]
        return change, refs, await self._queue(library, change)

    async def _queue(self, library: str, change: SettingsChange) -> str:
        """Queue the job of a change, or reuse a queued one that does at least as much.

        Only the library's unfinished jobs are read: a job to reuse is one still waiting.

        Args:
            library: The library ID.
            change: What the versions need.

        Returns:
            The job's ID.
        """
        reusable = {kind for kind, done in job_changes().items() if done.reach >= change.reach}
        for job in await self.jobs.list_unfinished_for_library(library):  # newest first
            if job.kind in reusable and job.state is JobState.QUEUED:
                return job.id
        queued = await self.enqueue_job(
            EnqueueJobCommand(kind=CHANGE_JOBS[change], library=library)
        )
        return queued.id
