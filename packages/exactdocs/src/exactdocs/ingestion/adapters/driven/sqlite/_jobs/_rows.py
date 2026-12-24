"""Jobs to and from the rows of the jobs table."""

import json
from collections.abc import Mapping
from typing import Any

from sqlalchemy import Row

from exactdocs.ingestion.adapters.driven.sqlite._rows import read_moment, stored_moment
from exactdocs.ingestion.constants._jobs import LEGACY_CODES
from exactdocs.ingestion.kinds import JobKind, JobState
from exactdocs.ingestion.models import (
    FileProblem,
    Job,
    JobId,
    Person,
    ProblemCode,
    RefKind,
    VersionOrigin,
)


def job_values(job: Job) -> Mapping[str, Any]:
    """Turn a job into the columns of its row.

    Args:
        job: The job.

    Returns:
        The column values; problems as JSON, moments as text.
    """
    return {
        "id": job.id,
        "kind": job.kind,
        "library": job.library,
        "version": job.version,
        "commit_sha": job.commit_sha,
        "ref_kind": job.ref_kind,
        "state": job.state,
        "done": job.done,
        "total": job.total,
        "problems": json.dumps(
            [{"path": p.path, "code": p.code, "reason": p.reason} for p in job.problems]
        ),
        "chunked": job.chunked,
        "reused": job.reused,
        "parsed": job.parsed,
        "taken": job.taken,
        "error": job.error,
        "error_code": job.error_code,
        "origin": job.origin.value,
        "created_at": stored_moment(job.created_at),
        "started_at": stored_moment(job.started_at),
        "finished_at": stored_moment(job.finished_at),
        "cancelled_by": job.cancelled_by,
        "cancelled_at": stored_moment(job.cancelled_at),
        "created_by_id": None if job.created_by is None else job.created_by.id,
        "created_by_name": None if job.created_by is None else job.created_by.username,
        "created_by_via": None if job.created_by is None else job.created_by.via,
    }


def _problem(raw: Mapping[str, str]) -> FileProblem:
    """Read a stored problem; a missing or unknown code (older or newer version) never fails.

    Args:
        raw: The problem's JSON object.

    Returns:
        The problem; a code it lacks is inferred from its text, else ``unreadable``.
    """
    path, reason = raw["path"], raw["reason"]
    try:
        code = ProblemCode(raw["code"])
    except KeyError, ValueError:
        if reason.startswith("larger than"):
            code = ProblemCode.TOO_LARGE
        elif not path:
            code = ProblemCode.TRUNCATED
        else:
            code = ProblemCode(LEGACY_CODES.get(reason, ProblemCode.UNREADABLE))
    return FileProblem(path=path, code=code, reason=reason)


def _origin(stored: str) -> VersionOrigin:
    """Read a stored origin; an unknown one (a newer release) counts as ``manual``: kept.

    Args:
        stored: The stored text.

    Returns:
        The origin.
    """
    try:
        return VersionOrigin(stored)
    except ValueError:
        return VersionOrigin.MANUAL


def read_job(row: Row) -> Job:
    """Read a job from its row.

    Args:
        row: A row of the jobs table.

    Returns:
        The job, with its problems and its count of front-matter notes.

    Raises:
        AssertionError: The row has no ``created_at``, which the schema forbids.
    """
    created_at = read_moment(row.created_at)
    if created_at is None:
        message = "created_at is NOT NULL"
        raise AssertionError(message)
    problems = tuple(_problem(p) for p in json.loads(row.problems))
    return Job(
        id=JobId(row.id),
        kind=JobKind(row.kind) if row.kind in JobKind else row.kind,  # a newer release's stays text
        library=row.library,
        version=row.version,
        commit_sha=row.commit_sha,
        ref_kind=None if row.ref_kind is None else RefKind(row.ref_kind),
        state=JobState(row.state),
        done=row.done,
        total=row.total,
        problems=problems,
        notes=sum(p.code.is_article_note for p in problems),
        chunked=row.chunked,
        reused=row.reused,
        parsed=row.parsed,
        taken=row.taken,
        error=row.error,
        error_code=row.error_code,
        origin=_origin(row.origin),
        created_at=created_at,
        started_at=read_moment(row.started_at),
        finished_at=read_moment(row.finished_at),
        cancelled_by=row.cancelled_by,
        cancelled_at=read_moment(row.cancelled_at),
        created_by=(
            None
            if row.created_by_id is None
            else Person(
                id=row.created_by_id,
                username=row.created_by_name or row.created_by_id,
                via=row.created_by_via,
            )
        ),
    )
