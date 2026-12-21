"""The branches whose newest job is a sync a person cancelled."""

from collections.abc import Mapping

from exactdocs.ingestion.kinds import IMPORT_KINDS, JobState
from exactdocs.ingestion.models import Job, RefKind


def cancelled_tips(
    newest: Mapping[str, Job], tips: Mapping[tuple[RefKind, str], str]
) -> dict[str, Job]:
    """Return the branches whose newest job is a sync a person cancelled at the tip they name now.

    Args:
        newest: The newest job of each version, by ref.
        tips: The commit of each advertised branch and tag.

    Returns:
        Those cancelled jobs, by ref.
    """
    return {
        ref: job
        for ref, job in newest.items()
        if job.state is JobState.CANCELLED
        and job.kind in IMPORT_KINDS
        and job.commit_sha is not None
        and tips.get((RefKind.BRANCH, ref)) == job.commit_sha
    }
