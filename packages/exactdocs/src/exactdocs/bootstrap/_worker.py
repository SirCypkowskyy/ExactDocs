"""Connect the DBOS worker to ingestion and the workflow database."""

import os
import signal
from typing import Any

from sqlalchemy import NullPool
from sqlalchemy.ext.asyncio import AsyncEngine

from exactdocs.bootstrap.constants import JOBS_FILE
from exactdocs.bootstrap.settings import Settings
from exactdocs.bootstrap.storage.database import ClosingQueuePool, is_postgres
from exactdocs.bootstrap.storage.executors import PostgresExecutorSlots
from exactdocs.ingestion import IngestionModule
from exactdocs.ingestion.adapters.driving.dbos_worker import DbosJobWorker
from exactdocs.ingestion.constants import QUEUE, SCHEDULE, STEPS_VERSION, WORKFLOW


def _stop_this_process() -> None:
    """Stop the server as ``SIGTERM`` does: another process took this one's executor slot.

    The orchestrator (or the operator) starts it again, and it takes a free slot then.
    """
    os.kill(os.getpid(), signal.SIGTERM)


def _dbos_database(settings: Settings, engine: AsyncEngine) -> dict[str, Any]:
    """Return where DBOS keeps its workflows: the app's PostgreSQL database, or its SQLite file.

    On PostgreSQL DBOS uses the same database, in a schema of its own (it never creates a
    database), and each process takes an executor slot. On SQLite it keeps ``jobs.sqlite``.

    Args:
        settings: The instance's settings.
        engine: The app's database.

    Returns:
        The job worker's database arguments.
    """
    if is_postgres(engine):
        return {
            "system_database_url": engine.url.render_as_string(hide_password=False),
            "system_schema": settings.dbos_system_schema,
            "executors": PostgresExecutorSlots(engine=engine, schema=settings.dbos_system_schema),
            "on_slot_lost": _stop_this_process,
            # A connection one of DBOS's threads returns after DBOS stopped is closed (#333).
            "engine_options": {"poolclass": ClosingQueuePool},
        }
    # NullPool: a connection one of DBOS's threads still holds when it stops is closed.
    return {"database": settings.data_dir / JOBS_FILE, "engine_options": {"poolclass": NullPool}}


def build_worker(
    settings: Settings, engine: AsyncEngine, ingestion: IngestionModule
) -> DbosJobWorker:
    """Bind the ingestion handlers and schedule to a worker without starting it.

    Args:
        settings: Polling, scheduling and database settings.
        engine: The application database.
        ingestion: The job handlers to run.

    Returns:
        The worker the server starts after migration.
    """
    return DbosJobWorker(
        run_job=ingestion.run_job,
        recover_jobs=ingestion.recover_jobs,
        submit_queued_jobs=ingestion.submit_queued_jobs,
        run_scheduled_checks=ingestion.run_scheduled_checks,
        switch_schedule=ingestion.switch_schedule,
        schedule_name=SCHEDULE,
        schedule=settings.auto_sync_schedule,
        poll_interval=settings.job_poll_seconds,
        queue=QUEUE,
        workflow=WORKFLOW,
        version=STEPS_VERSION,
        **_dbos_database(settings, engine),
    )
