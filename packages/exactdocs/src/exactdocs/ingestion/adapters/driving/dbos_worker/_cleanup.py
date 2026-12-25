"""``WorkflowCleanup``: deletes ended workflows and compacts DBOS's file."""

import asyncio
import logging
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from dbos import DBOS

from exactdocs.ingestion.adapters.driving.dbos_worker._upkeep import tick_retention, vacuum
from exactdocs.ingestion.constants._jobs import (
    _DONE,
    _FORGET_POLL,
    _FORGET_TRIES,
    EVERY_MINUTE,
    SCHEDULE_WORKFLOW,
)

log = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, kw_only=True)
class WorkflowCleanup:
    """Deletes the workflows that ended, whose steps hold the whole text of an import."""

    database: Path | None = None
    """DBOS's SQLite file (its workflows and their steps), unless ``system_database_url`` is set."""
    system_database_url: str | None = None
    """A PostgreSQL database for DBOS's tables instead of the file: the app's own database."""
    schedule: str = EVERY_MINUTE
    """When it ticks: a DBOS cron expression with seconds. Libraries are due by their interval."""

    async def _forget(self, job_id: str) -> None:
        """Delete a finished workflow (its steps hold the whole text of an import).

        Once no workflow is left, the file is compacted: deleted steps only free pages.

        Args:
            job_id: The workflow's ID: a job's, or a tick's.
        """
        try:
            ended = await self._ended(job_id)
            if ended:
                await DBOS.delete_workflow_async(job_id)
        except Exception:  # the next start deletes it
            log.exception("could not delete the finished workflow of job %s", job_id)
        else:
            if ended:
                await self._reclaim()

    @staticmethod
    async def _ended(job_id: str) -> bool:
        """Wait until DBOS has recorded the end of the workflow; ``False`` if it never does.

        Args:
            job_id: The workflow's ID.

        Returns:
            True once DBOS records it ended; False when it is unknown or does not end in time.
        """
        for _ in range(_FORGET_TRIES):
            status = await DBOS.get_workflow_status_async(job_id)
            if status is None:
                return False
            if status.status in _DONE:
                return True
            await asyncio.sleep(_FORGET_POLL)
        return False

    async def prune_ticks(self) -> None:
        """Delete the ended tick workflows older than ``tick_retention`` of the schedule."""
        before = datetime.now(UTC) - tick_retention(self.schedule)
        ended = await DBOS.list_workflows_async(
            name=SCHEDULE_WORKFLOW,
            status=sorted(_DONE),
            end_time=before.isoformat(),
            load_input=False,
            load_output=False,
        )
        if ended:
            await DBOS.delete_workflows_async([w.workflow_id for w in ended])

    async def _reclaim(self) -> None:
        """Give the free pages of DBOS's file back (``VACUUM``) when no workflow is left in it.

        PostgreSQL reclaims space itself (autovacuum): nothing to do there.
        """
        if self.database is None or self.system_database_url is not None:
            return
        try:
            if await DBOS.list_workflows_async(load_input=False, load_output=False, limit=1):
                return
            await asyncio.to_thread(vacuum, self.database)
        except Exception:  # only space: tried again after the next job
            log.exception("could not compact %s", self.database)
