"""Queue the import of a branch that moved since the version was imported."""

import logging
from collections.abc import Callable

from exactdocs.ingestion.constants import UNEXPECTED_ERROR
from exactdocs.ingestion.dtos import EnqueueJobCommand, SyncedVersion
from exactdocs.ingestion.errors import VersionImportingError
from exactdocs.ingestion.kinds import JobKind
from exactdocs.ingestion.models import ImportedRef, RefKind, SyncStatus
from exactdocs.ingestion.ports.driving import EnqueueJob
from exactdocs.ingestion.use_cases._libraries._sync._stamp import Stamp

log = logging.getLogger(__name__)


async def queue_moved(
    enqueue_job: EnqueueJob,
    library: str,
    current: ImportedRef,
    tip: str,
    outcome: Callable[[SyncStatus, str, str | None], SyncedVersion],
    stamp: Stamp,
) -> SyncedVersion:
    """Queue the import of a branch that moved.

    Args:
        enqueue_job: Queues the import.
        library: The library ID.
        current: The version.
        tip: The commit the branch names now.
        outcome: Describes the version's outcome.
        stamp: Who the import is queued by (``enqueue_job`` names the person itself).

    Returns:
        ``queued``; ``importing`` when another request queued it first; ``failed`` when it
        could not be queued.
    """
    try:
        job = await enqueue_job(
            EnqueueJobCommand(
                kind=JobKind.REFRESH,  # fails, not resurrects, if the version was removed since
                library=library,
                version=current.ref,
                commit_sha=tip,
                ref_kind=RefKind.BRANCH,
                origin=stamp.origin,
            )
        )
    except VersionImportingError:  # another request queued it since the check above
        return outcome(SyncStatus.IMPORTING, current.commit_sha, None)
    except Exception:
        # The imports queued for other branches stay queued; this one is reported, not lost.
        log.exception("could not queue the sync of %s in %s", current.ref, library)
        return outcome(SyncStatus.FAILED, current.commit_sha, None).model_copy(
            update={"error_code": UNEXPECTED_ERROR, "error": "the import could not be queued"}
        )
    return outcome(SyncStatus.QUEUED, tip, job.id)
