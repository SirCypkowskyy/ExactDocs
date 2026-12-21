"""The settings change each re-processing job applies, and the one still to redo."""

from collections.abc import Sequence

from exactdocs.ingestion.kinds import CHANGE_JOBS, JobKind
from exactdocs.ingestion.models import Job, JobState, SettingsChange


def job_changes() -> dict[JobKind, SettingsChange]:
    """The settings change each re-processing job applies.

    Returns:
        ``CHANGE_JOBS`` the other way round.
    """
    return {kind: SettingsChange(change) for change, kind in CHANGE_JOBS.items()}


def unhealed(jobs: Sequence[Job]) -> SettingsChange | None:
    """Return the widest re-processing that failed and was not redone since (newest first).

    A cancelled one counts as failed: it stopped with some versions not re-processed.

    A failed job is redone by any later job of the same or a greater reach that succeeded, or
    is still queued or running (it reads the settings when it runs): a failed ``reprocess``
    stays unhealed after a ``retag`` or a ``rechunk``, which do not re-import.

    Args:
        jobs: The library's jobs, newest first.

    Returns:
        The change to redo, or ``None``.
    """
    covered = 0
    worst: SettingsChange | None = None
    for job in jobs:
        change = job_changes().get(job.kind)
        if change is None:
            continue
        if job.state in {JobState.FAILED, JobState.CANCELLED}:
            if change.reach > covered and (worst is None or change.reach > worst.reach):
                worst = change
        else:
            covered = max(covered, change.reach)
    return worst
