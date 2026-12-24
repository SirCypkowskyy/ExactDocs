"""``WorkflowRuns``: the bodies of the two workflows, a job and a tick of the schedule."""

import asyncio
import contextvars
import logging
import threading
from collections.abc import Callable, Coroutine
from dataclasses import dataclass, field
from datetime import datetime

from dbos import DBOS

from exactdocs.ingestion.adapters.driving.dbos_worker._cleanup import WorkflowCleanup
from exactdocs.ingestion.adapters.driving.dbos_worker._tasks import ignore_error
from exactdocs.ingestion.ports.driven import ExecutorSlots
from exactdocs.ingestion.ports.driving import RunJob, RunScheduledChecks, SwitchSchedule

log = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, kw_only=True)
class WorkflowRuns(WorkflowCleanup):
    """Runs a job or a tick of the scheduled checks, then forgets its workflow."""

    run_job: RunJob
    """Runs one job to its end: the body of the workflow."""
    run_scheduled_checks: RunScheduledChecks | None = None
    """One tick of the libraries' scheduled checks; without it no schedule is kept."""
    switch_schedule: SwitchSchedule | None = None
    """Pauses the schedule while no library has one (an idle server then writes nothing)."""
    schedule_name: str = "exactdocs-scheduled-checks"
    """The DBOS schedule; the one ``adapters.driven.dbos.DbosScheduleSwitch`` pauses."""
    executors: ExecutorSlots | None = None
    """With ``system_database_url``: the executor IDs of the processes sharing the queue. Without,
    the process is DBOS's one ``local`` executor."""
    _running: set[asyncio.Task[None]] = field(default_factory=set, init=False, repr=False)
    """The tasks of the jobs and ticks running now."""
    job_ids: set[str] = field(default_factory=set, init=False, repr=False)
    """The jobs this process is running now."""
    _lost: threading.Event = field(default_factory=threading.Event, init=False, repr=False)
    """Set once the slot is lost: no job starts here any more."""
    _refused: set[str] = field(default_factory=set, init=False, repr=False)
    """Jobs DBOS handed over after the slot was lost: queued again for another process."""
    _forgetting: set[asyncio.Task[None]] = field(default_factory=set, init=False, repr=False)
    """The tasks deleting finished workflows."""

    async def run_workflow(self, job_id: str) -> None:
        """Run the job (the workflow); a resumed workflow skips the steps it completed.

        Once the slot is lost no job starts: the workflow ends cancelled, stays pending, and
        ``_halt`` queues it again for another process.

        Args:
            job_id: The job's ID, also the workflow's.

        Raises:
            CancelledError: The slot is lost: the job must run in another process.
        """
        if self._lost.is_set():
            self._refused.add(job_id)
            raise asyncio.CancelledError
        task = asyncio.current_task()
        if task is not None:
            self._running.add(task)
            task.add_done_callback(ignore_error)
        self.job_ids.add(job_id)
        try:
            await self.run_job(job_id)
        finally:
            self.job_ids.discard(job_id)
            if task is not None:
                self._running.discard(task)
        # Outside the workflow's context: DBOS would take its calls for steps of the job.
        forget = asyncio.get_running_loop().create_task(
            self._forget(job_id), context=contextvars.Context()
        )
        self._forgetting.add(forget)
        forget.add_done_callback(self._forgetting.discard)
        forget.add_done_callback(ignore_error)

    async def _apply_schedule(
        self, tick: Callable[[datetime, object], Coroutine[object, object, None]]
    ) -> None:
        """Keep the DBOS schedule in line with ``run_scheduled_checks`` and ``schedule``.

        Args:
            tick: The registered tick workflow.
        """
        if self.run_scheduled_checks is None:
            await DBOS.delete_schedule_async(self.schedule_name)
            return
        await DBOS.apply_schedules_async(
            [{"schedule_name": self.schedule_name, "workflow_fn": tick, "schedule": self.schedule}]
        )
        if self.switch_schedule is not None:
            await self.switch_schedule()  # paused again at once while no library has one

    async def _tick(self) -> None:
        """Run one tick (the scheduled workflow), then delete its workflow.

        The checks run outside the workflow's context: the jobs they queue are workflows of
        their own, not steps of this one, and a tick needs no durability (the next one checks
        whatever this one did not).
        """
        if self.run_scheduled_checks is None:
            return
        task = asyncio.current_task()
        if task is not None:
            self._running.add(task)
            task.add_done_callback(ignore_error)
        workflow_id = DBOS.workflow_id
        try:
            await asyncio.get_running_loop().create_task(
                self._check(self.run_scheduled_checks), context=contextvars.Context()
            )
        finally:
            if task is not None:
                self._running.discard(task)
        # With several processes the tick's workflow stays (``prune_ticks``): DBOS starts a tick
        # only if its workflow ID is new, and another process's scheduler may come late.
        if workflow_id is not None and self.executors is None:
            forget = asyncio.get_running_loop().create_task(
                self._forget(workflow_id), context=contextvars.Context()
            )
            self._forgetting.add(forget)
            forget.add_done_callback(self._forgetting.discard)
            forget.add_done_callback(ignore_error)

    @staticmethod
    async def _check(run_scheduled_checks: RunScheduledChecks) -> None:
        """Run one tick's checks; a failure is logged, and the next tick tries again.

        Args:
            run_scheduled_checks: One tick of the scheduled checks.
        """
        try:
            await run_scheduled_checks()
        except Exception:  # the next tick tries again
            log.exception("the scheduled checks failed")
