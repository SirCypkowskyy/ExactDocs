"""Which workflows to delete, how long ticks are kept, and giving free pages back."""

import sqlite3
from collections.abc import Collection, Sequence
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path

from croniter import croniter
from dbos import WorkflowStatus

from exactdocs.ingestion.constants._jobs import _MIN_TICK_RETENTION, _VACUUM_ABOVE


def sort_workflows(
    workflows: Sequence[WorkflowStatus],
    version: str,
    ours: Collection[str] | None,
    live_states: Collection[str],
) -> tuple[set[str], set[str]]:
    """Split the workflows a starting worker finds into the stale and the live.

    A workflow of an executor not in ``ours`` (another live process) is never stale, whatever
    its version, and is live while it is queued or running. One of ours (``None``: every
    executor is ours) is stale when it ended or another ``version`` started it.

    Args:
        workflows: Every workflow DBOS has.
        version: This build's ``STEPS_VERSION``.
        ours: The executors this process answers for, or ``None`` for all.
        live_states: The statuses of a queued or running workflow.

    Returns:
        The IDs to delete, and the IDs a workflow will resume (their jobs are left alone).
    """
    stale, live = set(), set()
    for workflow in workflows:
        mine = ours is None or workflow.executor_id in ours
        if workflow.status in live_states and (not mine or workflow.app_version == version):
            live.add(workflow.workflow_id)
        elif mine:
            stale.add(workflow.workflow_id)
    return stale, live


def tick_retention(schedule: str) -> timedelta:
    """Return how long an ended tick workflow is kept when several processes share the schedule.

    Two of the schedule's intervals (DBOS's scheduler may come up to a tenth of one late), and
    at least 10 minutes.

    Args:
        schedule: The DBOS cron expression, seconds first.

    Returns:
        The retention.
    """
    times = croniter(schedule, datetime.now(UTC), second_at_beginning=True)
    first, second = times.get_next(datetime), times.get_next(datetime)
    return max(2 * (second - first), _MIN_TICK_RETENTION)


def vacuum(database: Path) -> None:
    """``VACUUM`` the file when at least half of it (and 1 MiB) is free pages.

    Args:
        database: DBOS's SQLite file.
    """
    with closing(sqlite3.connect(database, timeout=30, isolation_level=None)) as connection:
        free = connection.execute("PRAGMA freelist_count").fetchone()[0]
        pages = connection.execute("PRAGMA page_count").fetchone()[0]
        size = connection.execute("PRAGMA page_size").fetchone()[0]
        if free * 2 >= pages and free * size >= _VACUUM_ABOVE:
            connection.execute("VACUUM")
