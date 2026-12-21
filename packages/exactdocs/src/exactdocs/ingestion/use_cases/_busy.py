"""The refs of a library that a job is importing or about to import."""

from collections.abc import Sequence

from exactdocs.ingestion.constants import ACTIVE_JOB_STATES
from exactdocs.ingestion.kinds import IMPORT_KINDS
from exactdocs.ingestion.models import Job


def busy_refs(jobs: Sequence[Job]) -> dict[str, Job]:
    """Return the library's unfinished import jobs by ref.

    Args:
        jobs: The library's jobs; its unfinished ones are enough.

    Returns:
        Each queued or running import, by its version's ref.
    """
    return {
        job.version: job
        for job in jobs
        if job.kind in IMPORT_KINDS and job.state in ACTIVE_JOB_STATES and job.version
    }
