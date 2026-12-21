"""Run the scheduled checks that are due."""

import asyncio
import logging
from collections.abc import Sequence
from dataclasses import dataclass, field

from exactdocs.ingestion.dtos import ScheduledChecks, SyncLibraryCommand
from exactdocs.ingestion.errors import VersionImportingError
from exactdocs.ingestion.models import AutoSync, Credential, RemoteRefs, ResolvedRef, ref_tips
from exactdocs.ingestion.ports.driven import (
    AutoSyncStore,
    CredentialVault,
    GitRemote,
    JobRepository,
    LibrarySources,
    ScheduleSwitch,
)
from exactdocs.ingestion.ports.driving import EnqueueJob, RemoveVersion, SyncLibraryFromRefs
from exactdocs.ingestion.use_cases._failures import describe_failure, read_failure
from exactdocs.ingestion.use_cases._scheduling._auto_imports import AutoImports
from exactdocs.ingestion.use_cases._scheduling._settings._need import switch_to_need
from exactdocs.ingestion.use_cases._scheduling._tally import Tally
from exactdocs_kernel import Clock, DomainError, NotFoundError

log = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, kw_only=True)
class RunScheduledChecksUseCase:
    """Implements ``ports.driving.RunScheduledChecks``: one tick of the schedule (SYNC-02).

    The clock decides which libraries are due (``AutoSync.is_due``), so the schedule's own tick
    only needs to be finer than the shortest interval. Each due library is checked in turn:
    with a tag pattern the remote is asked for its tags and ``plan_auto_imports`` says what to
    queue (``auto`` imports, oldest first) and which ``auto`` versions to remove (through
    ``RemoveVersion``, which waits for nothing: a version being imported is left for the next
    check); with ``sync_branches`` the library is then re-synced by ``SyncLibrary`` from the
    same refs (listed once), which records its failures on the versions' jobs as a sync by hand
    does. What a check could not do is its ``last_error``; the check is recorded when it ends
    (compare-and-set: not over a schedule saved meanwhile), so a library that fails is tried
    again only after its interval. A schedule of a removed library is dropped, and the tick
    paused when none is left (``ScheduleSwitch``).
    """

    schedules: AutoSyncStore
    """Where schedules are kept and checks recorded."""
    sources: LibrarySources
    """Where a library's repository and versions are read."""
    remote: GitRemote
    """Lists a repository's refs."""
    vault: CredentialVault
    """Where the library's credential is kept."""
    jobs: JobRepository
    """Where jobs are stored."""
    clock: Clock
    """Tells the time: which libraries are due."""
    enqueue_job: EnqueueJob
    """Queues the ``auto`` imports."""
    sync_library: SyncLibraryFromRefs
    """Re-syncs the branches, from the refs listed for the tags."""
    remove_version: RemoveVersion
    """Removes the ``auto`` versions that fell out of ``keep_last``."""
    switch: ScheduleSwitch
    """Turns the tick off once no library has a schedule."""
    _running: asyncio.Lock = field(default_factory=asyncio.Lock, repr=False)
    """Held while a tick runs."""

    async def __call__(self) -> ScheduledChecks:
        """Check every due library; a tick that meets one still running does nothing.

        Returns:
            The libraries checked, the imports queued and the versions removed.
        """
        tally = Tally()
        if self._running.locked():
            return tally.out()
        async with self._running:
            now = self.clock.now()
            for auto_sync in await self.schedules.list_all():
                if auto_sync.is_due(now):
                    await self._check_one(auto_sync, tally)
        return tally.out()

    async def _check_one(self, auto_sync: AutoSync, tally: Tally) -> None:
        """Check one library and record the check; a removed library's schedule is dropped.

        Args:
            auto_sync: The library's schedule.
            tally: What the tick did so far; added to.
        """
        library = auto_sync.library
        try:
            error = await self._check(auto_sync, tally)
        except NotFoundError:  # the library was removed: so is its schedule
            await self.schedules.delete(library)
            await switch_to_need(self.schedules, self.switch)
            return
        except Exception as raised:
            log.exception("the scheduled check of %s failed", library)
            error = describe_failure(raised)
        tally.checked.append(library)
        # Recorded only if nobody saved (or turned off) the schedule while it was checked.
        await self.schedules.record_check(auto_sync, auto_sync.checked(self.clock.now(), error))

    async def _check(self, auto_sync: AutoSync, tally: Tally) -> str | None:
        """Import new tags, remove old ``auto`` versions and re-sync branches, as configured.

        Args:
            auto_sync: The library's schedule.
            tally: What the tick did so far; added to.

        Returns:
            What the check could not do, or None.
        """
        library = auto_sync.library
        source = await self.sources.get(library)
        errors: list[str] = []
        refs: RemoteRefs | None = None
        if auto_sync.tag_pattern is not None:
            credential: Credential | None = None
            try:
                credential = await self.vault.load(library, source.url.credential_scope)
                refs = await self.remote.list_refs(source.url, credential=credential)
            except DomainError as raised:
                errors.append(f"tags not checked: {read_failure(raised, credential)}")
            else:
                errors += await self._tags(auto_sync, ref_tips(refs), tally)
        if auto_sync.sync_branches:
            try:
                # The refs listed for the tags; without them (none, or the remote failed) the
                # sync asks itself, and records a failure on the versions' jobs.
                await self.sync_library(
                    SyncLibraryCommand(library=library), refs=refs, scheduled=True
                )
            except VersionImportingError:
                pass  # the branch is being imported already
            except DomainError as raised:  # also recorded on the versions' jobs
                errors.append(f"branches not synced: {raised}")
        return "; ".join(errors) or None

    async def _tags(
        self, auto_sync: AutoSync, tips: Sequence[ResolvedRef], tally: Tally
    ) -> list[str]:
        """Queue the imports and the removals ``plan_auto_imports`` asks for.

        Args:
            auto_sync: The library's schedule.
            tips: The refs the remote advertises.
            tally: What the tick did so far; added to.

        Returns:
            What could not be queued or removed.
        """
        return await AutoImports(
            sources=self.sources,
            jobs=self.jobs,
            clock=self.clock,
            enqueue_job=self.enqueue_job,
            remove_version=self.remove_version,
        ).run(auto_sync, tips, tally)
