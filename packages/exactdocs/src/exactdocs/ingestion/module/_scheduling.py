"""Scheduled checks and pushes: the schedules, the tick and the ``push`` handler."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Self

from exactdocs.ingestion.kinds import JobKind
from exactdocs.ingestion.module._absent._fallbacks import Fallbacks
from exactdocs.ingestion.module._defaults import wrapped
from exactdocs.ingestion.ports.driven import AccessPolicy, GitRemote, JobHandler, JobRepository
from exactdocs.ingestion.ports.driving import (
    DisableAutoSync,
    EnqueueJob,
    GetAutoSync,
    RemoveVersion,
    RunScheduledChecks,
    SetAutoSync,
    SwitchSchedule,
    SyncLibraryFromRefs,
)
from exactdocs.ingestion.use_cases import (
    AutoImports,
    DisableAutoSyncUseCase,
    GetAutoSyncUseCase,
    PushJobUseCase,
    RunScheduledChecksUseCase,
    SetAutoSyncUseCase,
    SwitchScheduleUseCase,
)
from exactdocs_kernel import Clock


@dataclass(frozen=True, slots=True, kw_only=True)
class Scheduling:
    """The ports of the scheduled checks, and the handler of ``push`` jobs."""

    get_auto_sync: GetAutoSync
    """Reads a library's scheduled check."""
    set_auto_sync: SetAutoSync
    """Turns a library's scheduled check on, or changes it."""
    disable_auto_sync: DisableAutoSync
    """Turns a library's scheduled check off."""
    switch_schedule: SwitchSchedule
    """Turns the tick on while any library has a schedule, off otherwise."""
    run_scheduled_checks: RunScheduledChecks
    """Runs one tick of the scheduled checks."""
    push: JobHandler
    """Runs a ``push`` job: syncs a branch, or checks for auto-imports after a tag."""

    @classmethod
    def build(
        cls,
        *,
        fallbacks: Fallbacks,
        remote: GitRemote,
        jobs: JobRepository,
        clock: Clock,
        enqueue_job: EnqueueJob,
        access: AccessPolicy,
        sync_library: SyncLibraryFromRefs,
        remove_version: RemoveVersion,
        wrap_handler: Callable[[JobKind, JobHandler], JobHandler] | None,
    ) -> Self:
        """Build the ports; scheduled checks run while at least one library has a schedule.

        Args:
            fallbacks: The shared adapters: sources, credentials, schedules and the switch.
            remote: Lists a repository's refs.
            jobs: Where jobs are stored.
            clock: Tells the time.
            enqueue_job: Queues the imports and syncs.
            access: Library roles.
            sync_library: Re-syncs a library's branch versions.
            remove_version: Removes the versions an auto-import replaces.
            wrap_handler: Wraps the ``push`` handler, given its kind; None: it runs as built.

        Returns:
            The ports and the ``push`` handler.
        """
        sources, vault = fallbacks.sources, fallbacks.vault
        schedules, switch = fallbacks.schedules, fallbacks.switch
        return cls(
            get_auto_sync=GetAutoSyncUseCase(sources=sources, schedules=schedules, access=access),
            set_auto_sync=SetAutoSyncUseCase(
                sources=sources, schedules=schedules, switch=switch, access=access
            ),
            disable_auto_sync=DisableAutoSyncUseCase(
                sources=sources, schedules=schedules, switch=switch, access=access
            ),
            switch_schedule=SwitchScheduleUseCase(schedules=schedules, switch=switch),
            run_scheduled_checks=RunScheduledChecksUseCase(
                schedules=schedules,
                sources=sources,
                remote=remote,
                vault=vault,
                jobs=jobs,
                clock=clock,
                enqueue_job=enqueue_job,
                sync_library=sync_library,
                remove_version=remove_version,
                switch=switch,
            ),
            push=wrapped(
                JobKind.PUSH,
                PushJobUseCase(
                    sync_library=sync_library,
                    sources=sources,
                    remote=remote,
                    vault=vault,
                    schedules=schedules,
                    auto_imports=AutoImports(
                        sources=sources,
                        jobs=jobs,
                        clock=clock,
                        enqueue_job=enqueue_job,
                        remove_version=remove_version,
                    ),
                ),
                wrap_handler,
            ),
        )
