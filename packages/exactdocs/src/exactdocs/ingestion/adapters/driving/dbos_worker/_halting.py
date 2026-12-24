"""``WorkerHalt``: stops the running jobs and DBOS, at the end or once the slot is lost."""

import asyncio
import logging
import threading
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field

from dbos import DBOS, DBOSClient

from exactdocs.ingestion.adapters.driving.dbos_worker._runs import WorkflowRuns
from exactdocs.ingestion.adapters.driving.dbos_worker._tasks import request_cancel
from exactdocs.ingestion.constants._jobs import _HALT_JOBS_SHARE, _THREADS

log = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, kw_only=True)
class WorkerHalt(WorkflowRuns):
    """Ends the running jobs and stops DBOS, once."""

    system_schema: str = "dbos"
    """With ``system_database_url``: the schema DBOS keeps its tables in."""
    queue: str
    """The DBOS queue jobs are enqueued on."""
    stop_grace: float = 1.0
    """How long a stopping worker lets a running job finish before cancelling it."""
    halt_timeout: float = 5.0
    """Hard bound on stopping the jobs and DBOS once the slot is lost (``_halt``): the running
    jobs get a share of it to end once cancelled, then DBOS is stopped whether they did or not."""
    _destroyed: threading.Event = field(default_factory=threading.Event, init=False, repr=False)
    """Set once DBOS was stopped in this run: teardown does not stop it twice."""

    async def _halt(self) -> None:
        """Stop taking jobs, cancel the running ones, stop DBOS, then queue the refused jobs again.

        From the moment the flag is set, a job DBOS still hands over is refused (its workflow
        stays pending, under this executor ID, which another process now holds). Once DBOS's
        threads are stopped nothing more can be handed over, so the refused jobs are queued
        again then, through a ``DBOSClient``: the process that now holds the ID would otherwise
        only find them when it restarts.

        It ends within ``halt_timeout`` (``check_slot`` cancels it then): the running jobs get
        ``_HALT_JOBS_SHARE`` of it to end once cancelled, then DBOS is stopped whether they did or
        not, so a job that delays its cancellation cannot keep DBOS dequeuing jobs here. Such a
        job may still be unwinding when the process is asked to stop; its next step finds DBOS
        gone. The normal teardown that follows waits for it (``stop_grace``, then until it ends):
        a job that ignores its cancellation holds the graceful shutdown up to ``serve``'s
        ``timeout_graceful_shutdown``, or until the restart policy kills the process.

        Narrow windows remain. A job DBOS dequeued but whose workflow had not started when DBOS
        stopped is neither run nor refused: it stays pending under this ID until the process
        holding the ID restarts. And a job that was running when the slot was lost may have run
        a step here while its adopter ran it too (DBOS's ``owner_xid`` fencing stops this copy at
        its next step).
        """
        self._lost.set()
        try:
            await self._end_jobs()
            await self._destroy_dbos()
        except Exception:  # DBOS may still hand jobs over: queue those refused so far anyway
            log.exception("could not stop DBOS after the executor slot was lost")
        refused = sorted(self._refused)
        if refused and self.system_database_url is not None:
            try:
                await asyncio.to_thread(self._requeue, refused)
            except Exception:
                log.exception("could not queue jobs %s again", ", ".join(refused))

    async def _end_jobs(self) -> None:
        """Cancel the running jobs and wait ``_HALT_JOBS_SHARE`` of ``halt_timeout`` at most."""
        try:
            async with asyncio.timeout(self.halt_timeout * _HALT_JOBS_SHARE):
                await self._cancel(set(self._running))
        except TimeoutError:
            log.warning("stopping DBOS while %d job(s) still end", len(self._running))

    async def _destroy_dbos(self) -> None:
        """Stop DBOS (once: ``_halt`` may have done it already) and give the loop a new pool.

        DBOS made its own pool the loop's default executor and shuts it down: without a new
        one ``asyncio.to_thread`` would fail for the rest of the process.
        """
        if self._destroyed.is_set():
            return
        self._destroyed.set()
        try:
            await asyncio.to_thread(DBOS.destroy, destroy_registry=True)
        finally:
            asyncio.get_running_loop().set_default_executor(ThreadPoolExecutor(_THREADS))

    def _requeue(self, workflow_ids: list[str]) -> None:
        """Queue workflows again from outside DBOS, which this process no longer runs.

        Args:
            workflow_ids: Pending workflows nobody runs.
        """
        client = DBOSClient(
            system_database_url=self.system_database_url,
            dbos_system_schema=self.system_schema,
        )
        try:
            client.resume_workflows(workflow_ids, queue_name=self.queue)
        finally:
            client.destroy()

    async def _stop(self) -> None:
        """Let the running jobs finish for ``stop_grace`` seconds, then cancel the rest."""
        if self._running:
            _, busy = await asyncio.wait(self._running, timeout=self.stop_grace)
            await self._cancel(busy)

    @staticmethod
    async def _cancel(tasks: set[asyncio.Task[None]]) -> None:
        """Cancel the tasks and wait until they end; ignore their errors.

        Only the tasks' own errors are ignored. A cancellation of the caller (a deadline such as
        ``halt_timeout``, a second stop) ends the wait at once: ``asyncio.wait`` does not wait
        for the tasks then, as ``gather`` does, so a task that delays its cancellation cannot
        hold its caller.

        Their errors are retrieved by the ``ignore_error`` callback each task gets when it is
        created (or, for a job, when it starts running).

        Args:
            tasks: The tasks.
        """
        request_cancel(tasks)
        if tasks:
            await asyncio.wait(tasks)
