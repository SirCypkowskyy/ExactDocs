"""Tags whose import failed, and when each may be tried again."""

from collections.abc import Sequence
from datetime import datetime, timedelta

from exactdocs.ingestion.constants import (
    PERMANENT_IMPORT_FAILURES,
    UNEXPECTED_BACKOFF_CAP,
    UNEXPECTED_ERROR,
)
from exactdocs.ingestion.constants._use_cases import _MAX_DOUBLINGS
from exactdocs.ingestion.kinds import IMPORT_KINDS
from exactdocs.ingestion.models import ImportedRef, Job, JobState


def failed_tags(
    jobs: Sequence[Job], versions: Sequence[ImportedRef], *, now: datetime, interval: timedelta
) -> set[tuple[str, str]]:
    """Return (ref, commit) of the refs that are no version and are not to be imported now.

    A failure the same commit would meet again (``PERMANENT_IMPORT_FAILURES``) holds the tag
    back until it moves, and so does an import a person cancelled (importing the tag by hand
    still works). An ``unexpected`` one (a bug, perhaps at that commit) backs off: after
    the n-th in a row at the same commit, the tag waits 2**(n-1) - 1 more check intervals, at
    most ``UNEXPECTED_BACKOFF_CAP``. Any other failure (an unreachable repository, a refused
    credential...) is tried at the next check.

    Args:
        jobs: The library's jobs, newest first.
        versions: The library's versions.
        now: The time of the check.
        interval: The library's check interval.

    Returns:
        The (tag, commit) pairs held back.
    """
    have = {v.ref for v in versions}
    imports: dict[str, list[Job]] = {}
    for job in jobs:  # newest first
        if job.version and job.kind in IMPORT_KINDS:
            imports.setdefault(job.version, []).append(job)
    held: set[tuple[str, str]] = set()
    for ref, tried in imports.items():
        last = tried[0]
        if ref in have or not last.commit_sha:
            continue
        if last.state is JobState.CANCELLED:  # a person stopped it: not again at this commit
            held.add((ref, last.commit_sha))
            continue
        if last.state is not JobState.FAILED:
            continue
        backing_off = (
            last.error_code == UNEXPECTED_ERROR
            and last.finished_at is not None
            and now < last.finished_at + _backoff(tried, interval)
        )
        if last.error_code in PERMANENT_IMPORT_FAILURES or backing_off:
            held.add((ref, last.commit_sha))
    return held


def _backoff(tried: Sequence[Job], interval: timedelta) -> timedelta:
    """How long after its last failure a tag that keeps failing ``unexpected`` waits.

    Args:
        tried: The tag's imports, newest first.
        interval: The library's check interval.

    Returns:
        The wait, doubling with each failure in a row, at most ``UNEXPECTED_BACKOFF_CAP``.
    """
    last = tried[0]
    in_a_row = 0
    for job in tried:  # newest first
        if (job.state, job.error_code, job.commit_sha) != (
            JobState.FAILED,
            UNEXPECTED_ERROR,
            last.commit_sha,
        ):
            break
        in_a_row += 1
    doublings = min(in_a_row - 1, _MAX_DOUBLINGS)
    return min(interval * (2**doublings - 1), UNEXPECTED_BACKOFF_CAP)
