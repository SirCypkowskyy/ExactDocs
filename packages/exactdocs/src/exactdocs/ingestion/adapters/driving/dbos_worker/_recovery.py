"""``JobRecovery``: recovers the unfinished jobs on start and hands queued ones over again."""

import asyncio
import logging
from collections.abc import Collection, Sequence
from dataclasses import dataclass

from dbos import DBOS, WorkflowStatus

from exactdocs.ingestion.adapters.driving.dbos_worker._slots import SlotWatch
from exactdocs.ingestion.adapters.driving.dbos_worker._upkeep import sort_workflows
from exactdocs.ingestion.constants._jobs import _LIVE
from exactdocs.ingestion.ports.driving import RecoverJobs, SubmitQueuedJobs

log = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, kw_only=True)
class JobRecovery(SlotWatch):
    """Recovers the jobs no workflow will resume, and submits queued jobs again."""

    recover_jobs: RecoverJobs
    """Recovers the unfinished jobs no workflow will resume, on start."""
    submit_queued_jobs: SubmitQueuedJobs
    """Hands the queued jobs to DBOS again, every ``resubmit_interval``."""
    resubmit_interval: float = 30.0
    """How often queued jobs are handed to DBOS again, in case one was not taken when queued."""

    async def _recover(self, executor_id: str | None) -> None:
        """Delete ended and outdated workflows, then recover the jobs no workflow will resume.

        With several processes (``executors``), only this executor's workflows and those of
        executors no live process holds are deleted or recovered: a live process's workflows,
        of any version, are its own business (a rolling upgrade). See ``sort_workflows``.
        Processes that start together take turns, listing included: a stale workflow is queued
        again under the same ID, which an older list would have the next process delete. What
        another version left in the queue is this version's by then (``ExecutorSlots.recovering``).

        Args:
            executor_id: This process's executor ID, or ``None`` for the one ``local``.
        """
        if self.executors is None or executor_id is None:
            workflows = await DBOS.list_workflows_async(load_input=False, load_output=False)
            await self._recover_these(workflows, None)
            return
        async with self.executors.recovering(self.version):
            workflows = await DBOS.list_workflows_async(load_input=False, load_output=False)
            others = {
                w.executor_id for w in workflows if w.executor_id and w.executor_id != executor_id
            }
            async with self.executors.orphaned(others) as dead:
                await self._recover_these(workflows, {executor_id, *dead})

    async def _recover_these(
        self, workflows: Sequence[WorkflowStatus], ours: Collection[str] | None
    ) -> None:
        """Delete the stale ones among ``workflows``, then recover the jobs of the others.

        Args:
            workflows: Every workflow DBOS has.
            ours: The executors whose workflows this process may delete; ``None`` for all.
        """
        stale, _ = sort_workflows(workflows, self.version, ours, _LIVE)
        if stale:
            await DBOS.delete_workflows_async(sorted(stale))
        await self._reclaim()

        async def resuming() -> Collection[str]:
            """List the live workflows, as they are when asked: other processes start jobs.

            Returns:
                Their IDs, the jobs'.
            """
            now = await DBOS.list_workflows_async(load_input=False, load_output=False)
            return sort_workflows(now, self.version, ours, _LIVE)[1]

        await self.recover_jobs(resuming=resuming)

    async def _resubmit(self) -> None:
        """Hand the queued jobs to DBOS again now and then (queuing an ID twice is a no-op).

        On PostgreSQL it also deletes the tick workflows that are old enough (``prune_ticks``).
        """
        while True:
            await asyncio.sleep(self.resubmit_interval)
            try:
                if self.executors is not None:
                    await self.prune_ticks()
                await self.submit_queued_jobs()
            except Exception:
                log.exception("could not hand the queued jobs to DBOS again")
