"""``DbosJobWorker``: starts DBOS, registers the workflows and the queue, and stops it all."""

import asyncio
import contextvars
import threading
from collections.abc import AsyncGenerator, Callable, Coroutine, Mapping
from contextlib import AsyncExitStack, asynccontextmanager
from dataclasses import dataclass, field
from datetime import datetime

from dbos import DBOS, DBOSConfig

from exactdocs.ingestion.adapters.driving.dbos_worker._recovery import JobRecovery
from exactdocs.ingestion.adapters.driving.dbos_worker._tasks import (
    ignore_error,
    log_failed,
    request_cancel,
)
from exactdocs.ingestion.constants._jobs import _THREADS, _WAIT_FOR_OTHER, SCHEDULE_WORKFLOW

# DBOS keeps one instance per process (its registry and its threads are module state), so one
# worker runs at a time per process; a second would take over the first one's workflows.
_one_per_process = threading.Lock()


@dataclass(frozen=True, slots=True, kw_only=True)
class DbosJobWorker(JobRecovery):
    """Runs queued jobs through DBOS; ``RunJob`` is the workflow, so a job resumes after a crash.

    ``queue``, ``workflow`` and ``version`` must be the ones the driven adapter enqueues with
    (``adapters.driven.dbos``); the composition root passes them.
    """

    engine_options: Mapping[str, object] = field(default_factory=dict)
    """SQLAlchemy engine options for that file: the composition root picks ``NullPool``, so that
    a connection one of DBOS's threads still holds when it stops is closed, not left behind."""
    concurrency: int = 2
    """How many jobs this process runs at once (of different libraries)."""
    poll_interval: float = 1.0
    """How often DBOS looks for a queued job to start: an idle server only polls this often."""

    def __post_init__(self) -> None:
        """Refuse slot timings that would let two processes run one job.

        Raises:
            ValueError: A process could still be running its jobs when another one adopts them,
                or a starting process could resume a slot's jobs before the slot's last holder
                has stopped them.
        """
        stop_by = self.slot_give_up + self.slot_check_interval + self.slot_check_timeout
        stop_by += self.halt_timeout
        if stop_by >= self.adopt_grace:
            message = (
                f"adopt_grace ({self.adopt_grace} s) must exceed slot_give_up + "
                f"slot_check_interval + slot_check_timeout + halt_timeout ({stop_by} s)"
            )
            raise ValueError(message)
        if self.executors is not None:
            needed = self.slot_check_interval + self.slot_check_timeout + self.halt_timeout
            if self.executors.claim_grace <= needed:
                message = (
                    f"the executors' claim_grace ({self.executors.claim_grace} s) must exceed "
                    f"slot_check_interval + slot_check_timeout + halt_timeout ({needed} s)"
                )
                raise ValueError(message)

    @asynccontextmanager
    async def running(self) -> AsyncGenerator[None]:
        """Start DBOS, resume or re-queue the unfinished jobs, run them, then stop.

        On start, DBOS resumes the workflows it has (jobs that were queued or running); every
        other unfinished job is recovered (``RecoverJobs``: its hook runs, then it is queued
        again from the beginning) and submitted. Workflows that ended, or that another
        ``version`` started, are deleted first. Stopping lets running jobs finish for
        ``stop_grace`` seconds, then cancels them: a cancelled job stays ``running`` and its
        workflow pending, so the next start resumes it.

        Yields:
            Nothing; the jobs run until the block ends.

        Raises:
            RuntimeError: Another worker of this process did not stop in time.
        """
        # A worker that is still stopping (a server in another thread) is waited for.
        if not await asyncio.to_thread(_one_per_process.acquire, timeout=_WAIT_FOR_OTHER):
            message = "a DBOS job worker is already running in this process"
            raise RuntimeError(message)
        try:
            async with AsyncExitStack() as stack:
                executor_id = None
                self._confirmed.clear()
                if self.executors is not None:
                    # Read before the claim, so never later than the moment the slot was taken:
                    # the give-up clock counts from there, however long DBOS then takes to start.
                    claiming = self.monotonic()
                    executor_id = await stack.enter_async_context(self.executors.claim())
                    self._confirmed["at"] = claiming
                    await self._confirm_claim(executor_id, self.executors)
                async with self._dbos(executor_id):
                    yield
        finally:
            _one_per_process.release()

    @asynccontextmanager
    async def _dbos(self, executor_id: str | None) -> AsyncGenerator[None]:
        """Configure and launch DBOS, recover, run, then stop and destroy it.

        Args:
            executor_id: This process's executor ID; ``None`` keeps DBOS's ``local``.

        Yields:
            Nothing, while jobs run.
        """
        self._destroyed.clear()
        self._lost.clear()
        self._refused.clear()
        self._suspects.clear()  # a slot counts as free only from what this run saw
        DBOS(config=self._config(executor_id))
        try:

            async def run(job_id: str) -> None:
                """Run one job: the workflow (DBOS wraps functions, not bound methods).

                Args:
                    job_id: The job's ID, also the workflow's.
                """
                await self.run_workflow(job_id)

            async def tick(scheduled_at: datetime, context: object) -> None:
                """Run one tick of the scheduled checks: the schedule's workflow.

                Args:
                    scheduled_at: When the tick was due (unused: the clock decides).
                    context: DBOS's schedule context (unused).
                """
                del scheduled_at, context
                await self._tick()

            DBOS.workflow(name=self.workflow)(run)
            DBOS.workflow(name=SCHEDULE_WORKFLOW)(tick)
            DBOS.launch()  # here, on the running loop: DBOS then runs workflows on it
            background: set[asyncio.Task[None]] = set()
            try:
                # DBOS resumes this executor's workflows from launch on: the watchdog runs from
                # here, through the rest of the startup, not only once it is over.
                watch = None
                if executor_id is not None and self.executors is not None:
                    watch = asyncio.create_task(
                        self._watch(executor_id, self.executors), context=contextvars.Context()
                    )
                    watch.add_done_callback(ignore_error)
                    background.add(watch)
                await self._start(executor_id, tick, watch)
                resubmit = asyncio.create_task(self._resubmit(), context=contextvars.Context())
                resubmit.add_done_callback(ignore_error)
                background.add(resubmit)
                yield
            finally:
                await self._cancel(background)
        finally:
            try:
                await self._stop()
                await self._cancel(self._forgetting)  # the next start deletes what they had left
            finally:
                # Also when the stop is cancelled (a second stop, during ``stop_grace``): no task
                # may outlive DBOS uncancelled. Only the wait below may be skipped then.
                request_cancel(self._running | self._forgetting)
                await self._destroy_dbos()
            await self._cancel(self._running | self._forgetting)

    async def _start(
        self,
        executor_id: str | None,
        tick: Callable[[datetime, object], Coroutine[object, object, None]],
        watch: asyncio.Task[None] | None,
    ) -> None:
        """Register the queue, recover the unfinished jobs and apply the schedule, watched.

        Args:
            executor_id: This process's executor ID, or ``None``.
            tick: The schedule's workflow.
            watch: The watchdog, already running; ``None`` without ``executors``.

        Raises:
            RuntimeError: The slot was lost while the worker started: the watchdog stopped the
                jobs and DBOS (and asked for the process to stop), and the startup was cancelled.
        """
        startup = asyncio.create_task(self._startup(executor_id, tick))
        startup.add_done_callback(ignore_error)
        if watch is None:
            await startup
            return
        try:
            await asyncio.wait({startup, watch}, return_when=asyncio.FIRST_COMPLETED)
            if startup.done() and not self._lost.is_set():
                startup.result()  # its error, if it failed
                return
            # Lost while starting: let the watchdog finish stopping (bounded by halt_timeout),
            # then stop the startup, which may still be waiting on DBOS or on a recovery hook.
            await asyncio.wait({watch})
        finally:
            # Also when the caller is cancelled: the startup must not outlive the worker.
            await self._cancel({startup})
            if self._lost.is_set():
                log_failed(startup, "the job worker's startup failed too")
        message = f"executor slot {executor_id} was lost while the job worker started"
        raise RuntimeError(message)

    async def _startup(
        self,
        executor_id: str | None,
        tick: Callable[[datetime, object], Coroutine[object, object, None]],
    ) -> None:
        """Register the queue, recover the unfinished jobs, then apply the schedule.

        Args:
            executor_id: This process's executor ID, or ``None``.
            tick: The schedule's workflow.
        """
        await DBOS.register_queue_async(
            self.queue,
            worker_concurrency=self.concurrency,
            partition_concurrency=1,
            polling_interval_sec=self.poll_interval,
            on_conflict="always_update",
        )
        await self._recover(executor_id)
        await self._apply_schedule(tick)

    def _config(self, executor_id: str | None) -> DBOSConfig:
        """Return DBOS's configuration: its system database, executor and limits.

        Args:
            executor_id: This process's executor ID, or ``None``.

        Returns:
            The configuration.
        """
        config = DBOSConfig(
            name="exactdocs",
            system_database_url=self.system_database_url or f"sqlite:///{self.database}",
            application_version=self.version,
            db_engine_kwargs=dict(self.engine_options),
            log_level="WARNING",
            notification_listener_polling_interval_sec=self.poll_interval,
            # DBOS makes its pool the loop's default executor (`asyncio.to_thread`); a
            # workflow holds one of its threads while it runs.
            max_executor_threads=_THREADS + self.concurrency,
        )
        if self.system_database_url is not None:
            config["dbos_system_schema"] = self.system_schema
        if executor_id is not None:
            config["executor_id"] = executor_id
        return config
