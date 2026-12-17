"""How the memory and SQL job stores apply the same search and count filters."""

from collections.abc import Iterable
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import Select, Table, func, or_, select

from exactdocs.ingestion.kinds import JobKind
from exactdocs.ingestion.models import Job, JobFilter
from exactdocs_kernel import like_pattern


def matching(jobs: Iterable[Job], job_filter: JobFilter) -> list[Job]:
    """Return the jobs that pass the filter, in no particular order.

    Args:
        jobs: The jobs of known kinds.
        job_filter: Which jobs.

    Returns:
        The matching jobs.
    """
    needle = job_filter.text.lower() if job_filter.text else None
    floor = job_filter.created_after
    ceiling = job_filter.created_before
    return [
        job
        for job in jobs
        if (job_filter.libraries is None or job.library in job_filter.libraries)
        and (not job_filter.states or job.state in job_filter.states)
        and (not job_filter.kinds or job.kind in job_filter.kinds)
        and (not job_filter.origins or job.origin in job_filter.origins)
        and (job_filter.version is None or job.version == job_filter.version)
        and (floor is None or job.created_at >= floor)
        and (ceiling is None or job.created_at < ceiling)
        and (
            needle is None
            or any(needle in (text or "").lower() for text in (job.version, job.library, job.error))
        )
    ]


def filtered(jobs: Table, job_filter: JobFilter) -> Select[Any]:
    """Build the query for the jobs that pass the filter, without order or limit.

    Args:
        jobs: The jobs table.
        job_filter: Which jobs.

    Returns:
        The query, selecting whole jobs.
    """
    query = select(jobs).where(jobs.c.kind.in_(tuple(JobKind)))
    if job_filter.libraries is not None:
        query = query.where(jobs.c.library.in_(sorted(job_filter.libraries)))
    if job_filter.states:
        query = query.where(jobs.c.state.in_(sorted(s.value for s in job_filter.states)))
    if job_filter.kinds:
        query = query.where(jobs.c.kind.in_(sorted(job_filter.kinds)))
    if job_filter.origins:
        query = query.where(jobs.c.origin.in_(sorted(o.value for o in job_filter.origins)))
    if job_filter.version is not None:
        query = query.where(jobs.c.version == job_filter.version)
    if job_filter.created_after is not None:
        query = query.where(jobs.c.created_at >= utc_text(job_filter.created_after))
    if job_filter.created_before is not None:
        query = query.where(jobs.c.created_at < utc_text(job_filter.created_before))
    if job_filter.text:
        pattern = like_pattern(job_filter.text)
        query = query.where(
            or_(
                func.lower(jobs.c.library).like(pattern, escape="\\"),
                func.lower(func.coalesce(jobs.c.version, "")).like(pattern, escape="\\"),
                func.lower(func.coalesce(jobs.c.error, "")).like(pattern, escape="\\"),
            )
        )
    return query


def utc_text(moment: datetime) -> str:
    """Spell a moment as the stored columns do, in UTC, so text order is time order.

    Args:
        moment: The moment (with an offset).

    Returns:
        ISO-8601 text with microseconds and a ``+00:00`` offset.
    """
    return moment.astimezone(UTC).isoformat(timespec="microseconds")
