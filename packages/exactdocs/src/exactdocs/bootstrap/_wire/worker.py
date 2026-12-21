"""What the server runs beside its requests: the DBOS worker and the release check.

``build_worker`` connects the worker to ingestion and the workflow database. ``release_check``
gives the optional daily check the instance's outbound connections.
"""

import os
import signal
from functools import partial
from typing import Any

from sqlalchemy import NullPool
from sqlalchemy.ext.asyncio import AsyncEngine

from exactdocs.bootstrap._wire.executors import PostgresExecutorSlots
from exactdocs.bootstrap.constants import JOBS_FILE
from exactdocs.bootstrap.network.clients import outbound_network
from exactdocs.bootstrap.network.outbound import routed_transport
from exactdocs.bootstrap.serving.release_check import ReleaseCheck
from exactdocs.bootstrap.settings import Settings
from exactdocs.bootstrap.storage.database import ClosingQueuePool, is_postgres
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


def release_check(settings: Settings, engine: AsyncEngine) -> ReleaseCheck:
    """Apply the outbound policy to the optional release check.

    Args:
        settings: Release and proxy settings.
        engine: Stores the operator's choice and the last check.

    Returns:
        The check, ready to start with the worker.
    """
    return ReleaseCheck(
        engine=engine,
        configured=settings.update_check,
        transport=partial(routed_transport, outbound_network(settings.outbound)),
    )
