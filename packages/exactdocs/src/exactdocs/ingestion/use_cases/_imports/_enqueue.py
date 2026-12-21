"""Queue the import of one ref."""

from exactdocs.ingestion.dtos import EnqueueJobCommand, JobSummary
from exactdocs.ingestion.kinds import JobKind
from exactdocs.ingestion.models import ResolvedRef, VersionOrigin
from exactdocs.ingestion.ports.driving import EnqueueJob


async def enqueue_import(
    enqueue_job: EnqueueJob,
    library: str,
    resolved: ResolvedRef,
    origin: VersionOrigin = VersionOrigin.MANUAL,
) -> JobSummary:
    """Queue the import of a ref already pinned to its commit.

    Args:
        enqueue_job: Queues the job.
        library: The library ID.
        resolved: The ref and its commit.
        origin: Who asked for the version.

    Returns:
        The queued import.
    """
    return await enqueue_job(
        EnqueueJobCommand(
            kind=JobKind.IMPORT,
            library=library,
            version=resolved.name,
            commit_sha=resolved.commit_sha,
            ref_kind=resolved.kind,
            origin=origin,
        )
    )
