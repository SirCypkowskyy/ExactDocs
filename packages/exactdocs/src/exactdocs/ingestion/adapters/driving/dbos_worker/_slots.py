"""``SlotWatch``: keeps this process's executor slot and adopts the jobs of stopped ones."""

import asyncio
import logging
import time
from collections.abc import Callable
from dataclasses import dataclass, field

from dbos import DBOS, WorkflowStatus

from exactdocs.ingestion.adapters.driving.dbos_worker._halting import WorkerHalt
from exactdocs.ingestion.kinds import SlotState
from exactdocs.ingestion.ports.driven import ExecutorSlots

log = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, kw_only=True)
class SlotWatch(WorkerHalt):
    """Watches the executor slot: no job may run in two processes for long."""

    workflow: str
    """The name the job workflow is registered under."""
    version: str
    """DBOS's application version: a workflow another version started is not resumed."""
    slot_check_interval: float = 2.0
    """With ``executors``: how often the worker checks that it still holds its slot, and looks
    for the jobs of stopped executors."""
    slot_check_timeout: float = 1.5
    """Bound on one whole slot check (``keep``, and the job check after a retake, share it): a
    ``keep`` that hangs counts as ``unknown``, a job check that runs out of it as ``lost``."""
    slot_give_up: float = 15.0
    """How long after its last confirmed hold the slot counts as lost while the database cannot
    be reached: a shorter outage is waited out, a longer one stops the process."""
    adopt_grace: float = 30.0
    """With ``executors``: how long a slot must stay free before its jobs are adopted. More than
    ``slot_give_up + slot_check_interval + slot_check_timeout + halt_timeout``: a process that
    lost its connection has stopped its jobs before anyone adopts them (checked at build)."""
    on_slot_lost: Callable[[], None] | None = None
    """Called when another process took this one's slot: the composition root stops the
    process (its jobs are then another executor's, and must not run here as well)."""
    monotonic: Callable[[], float] = time.monotonic
    """The clock ``adopt_grace`` is measured with (tests pass their own)."""
    _suspects: dict[str, float] = field(default_factory=dict, init=False, repr=False)
    """Executors whose slots were seen free, and since when (``monotonic``)."""
    _confirmed: dict[str, float] = field(default_factory=dict, init=False, repr=False)
    """When (``monotonic``) the slot was last confirmed held (key ``"at"``)."""

    async def _confirm_claim(self, executor_id: str, executors: ExecutorSlots) -> None:
        """Check the slot once just before DBOS starts, and count from there if it is still held.

        ``claim`` may have waited ``claim_grace`` for a slot that left pending jobs, as long as
        ``slot_give_up``: without this check a restarted process would start with its give-up
        time already spent, and an outage at its first watchdog check would stop it again. The
        clock is read before the check, so never later than the hold it confirms. A slot another
        process holds already fails the start before DBOS launches: DBOS would resume and dequeue
        this executor's jobs at once, though they are that process's now. Any other answer
        leaves the claim's reading: the watchdog decides (no DBOS to halt yet here).

        Args:
            executor_id: This process's executor ID.
            executors: The slots.

        Raises:
            RuntimeError: Another process holds the slot now (``keep`` already let go of the
                slot's connection, so the claim releases nothing).
        """
        checking = self.monotonic()
        try:
            state = await asyncio.wait_for(executors.keep(), self.slot_check_timeout)
        except TimeoutError:
            return
        except Exception:  # the watchdog's first check tries again
            log.exception("could not check executor slot %s before starting", executor_id)
            return
        if state is SlotState.LOST:
            message = (
                f"executor slot {executor_id} was taken by another process before the job"
                " worker started"
            )
            raise RuntimeError(message)
        if state is SlotState.HELD:
            self._confirmed["at"] = checking

    async def _watch(self, executor_id: str, executors: ExecutorSlots) -> None:
        """At once, then every ``slot_check_interval``: keep the slot, then adopt stopped jobs.

        A slot lost and taken again is fine only while no other process adopted this one's jobs
        meanwhile; otherwise, as when another process holds the slot, this process stops its
        jobs and asks to be stopped (``on_slot_lost``), so no job runs twice for long.

        The watcher starts as soon as DBOS has launched (DBOS resumes this executor's workflows
        from then on), while the queue is registered, the jobs recovered and the schedule
        applied. The slot was last confirmed at the claim, or by one check just before DBOS
        launched (``running``), so a slot lost during a slow startup is given up
        ``slot_give_up`` after that, and the startup fails.

        Args:
            executor_id: This process's executor ID.
            executors: The slots.
        """
        while True:
            try:
                state = await self.check_slot(executor_id, executors)
                if state is SlotState.LOST:
                    return
                if state is SlotState.HELD:
                    await self.adopt_orphans(executor_id, executors)
            except Exception:  # the next round tries again
                log.exception("could not check executor slot %s", executor_id)
            if self._lost.is_set():  # stopped, though not every part of it went through
                return
            await asyncio.sleep(self.slot_check_interval)

    async def check_slot(self, executor_id: str, executors: ExecutorSlots) -> SlotState:
        """Keep the slot; when it is lost, stop taking and running jobs and report it.

        A database that cannot be reached is not a lost slot: the worker waits, adopting
        nothing, and gives up ``slot_give_up`` after the slot was last confirmed, so it has
        stopped (``halt_timeout`` at most) before another process can adopt its jobs
        (``adopt_grace``). A slot another process holds is lost at once.

        The whole check, ``keep`` and the job check after a retake, shares one
        ``slot_check_timeout`` deadline: the halt starts at most that long after the check did,
        the bound the timing invariants count. A job check left without time counts as lost.

        Args:
            executor_id: This process's executor ID.
            executors: The slots.

        Returns:
            ``held`` (go on), ``unknown`` (go on, adopt nothing) or ``lost`` (stopped).
        """
        deadline = asyncio.get_running_loop().time() + self.slot_check_timeout
        try:
            async with asyncio.timeout_at(deadline):
                state = await executors.keep()
        except TimeoutError:
            state = SlotState.UNKNOWN
        if state is SlotState.RETAKEN:
            try:
                async with asyncio.timeout_at(deadline):
                    ours = await self._still_ours(executor_id)
            except TimeoutError:
                log.warning(
                    "executor slot %s was retaken but its jobs could not be checked within"
                    " %.1f s: counting it as lost",
                    executor_id,
                    self.slot_check_timeout,
                )
                ours = False
            state = SlotState.HELD if ours else SlotState.LOST
        if state is SlotState.UNKNOWN:
            last = self._confirmed.setdefault("at", self.monotonic())
            if self.monotonic() - last < self.slot_give_up:
                return SlotState.UNKNOWN
            state = SlotState.LOST
        if state is SlotState.HELD:
            self._confirmed["at"] = self.monotonic()
            return SlotState.HELD
        log.error("executor slot %s is lost: no more jobs run in this process", executor_id)
        try:
            await asyncio.wait_for(self._halt(), self.halt_timeout)
        except TimeoutError:
            log.exception(
                "stopping the jobs took over %.0f s; stopping the process", self.halt_timeout
            )
        except Exception:  # the process must stop all the same: _watch does not check again
            log.exception("stopping the jobs failed; stopping the process")
        finally:
            if self.on_slot_lost is not None:
                self.on_slot_lost()
        return SlotState.LOST

    async def _still_ours(self, executor_id: str) -> bool:
        """Tell whether every job running here is still this executor's pending workflow.

        Args:
            executor_id: This process's executor ID.

        Returns:
            ``False`` when another process adopted one while the slot was free.
        """
        for job_id in list(self.job_ids):
            status = await DBOS.get_workflow_status_async(job_id)
            if status is None or status.status != "PENDING" or status.executor_id != executor_id:
                return False
        return True

    async def adopt_orphans(self, executor_id: str, executors: ExecutorSlots) -> None:
        """Re-queue the pending workflows of executors no live process has held for a while.

        A process that died with running jobs leaves their workflows pending under its executor
        ID. DBOS resumes them when a process starts under that ID; this covers the IDs no process
        takes again (fewer processes than before). A slot must be seen free for ``adopt_grace``
        first, so a live process whose connection dropped takes it back before anyone adopts.

        Args:
            executor_id: This process's executor ID.
            executors: The slots.
        """
        pending = await self._pending()
        others = {w.executor_id for w in pending if w.executor_id and w.executor_id != executor_id}
        async with executors.orphaned(others) as dead:
            now = self.monotonic()
            for gone in set(self._suspects) - set(dead):
                del self._suspects[gone]
            ripe = sorted(
                d for d in dead if now - self._suspects.setdefault(d, now) >= self.adopt_grace
            )
            if not ripe:
                return
            # Listed again under the dead executors' locks: no other process can adopt these now,
            # so none of them has started anywhere else since.
            stranded = [w.workflow_id for w in await self._pending(executor_ids=ripe)]
            if stranded:
                log.warning("resuming %d job(s) of stopped executors", len(stranded))
                await DBOS.resume_workflows_async(stranded, queue_name=self.queue)
            for adopted in ripe:
                del self._suspects[adopted]

    async def _pending(self, *, executor_ids: list[str] | None = None) -> list[WorkflowStatus]:
        """Return the pending job workflows of this version, of some executors or of all.

        Args:
            executor_ids: Only these executors' workflows; ``None`` for every executor's.

        Returns:
            Their statuses.
        """
        return await DBOS.list_workflows_async(
            status="PENDING",
            name=self.workflow,
            app_version=self.version,
            executor_id=executor_ids,
            load_input=False,
            load_output=False,
        )
