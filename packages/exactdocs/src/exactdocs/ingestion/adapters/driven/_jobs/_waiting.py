"""The read-only check before a worker takes the write lock to claim a job."""

from typing import Any

from sqlalchemy import CompoundSelect, Table, select

from exactdocs.ingestion.kinds import JobKind
from exactdocs.ingestion.models import JobState


def waiting_jobs(jobs: Table) -> CompoundSelect[Any]:
    """Read one claimable kind and all unknown queued IDs for the shared warning filter.

    Args:
        jobs: The jobs table.

    Returns:
        A single query. Only the existence of a known kind matters here. The atomic update
        still chooses the oldest job whose library is free.
    """
    queued = select(jobs.c.id, jobs.c.kind).where(jobs.c.state == JobState.QUEUED)
    known = jobs.c.kind.in_(tuple(JobKind))
    first = queued.where(known).limit(1).subquery()
    return select(first).union_all(queued.where(~known))
