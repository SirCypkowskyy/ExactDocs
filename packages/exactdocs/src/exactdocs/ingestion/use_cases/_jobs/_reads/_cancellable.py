"""Which of the jobs shown the caller may cancel now."""

from collections.abc import Sequence

from exactdocs.ingestion.models import Access, Job
from exactdocs.ingestion.ports.driven import AccessPolicy


async def cancellable_ids(access: AccessPolicy, jobs: Sequence[Job]) -> set[str]:
    """Return the IDs of the jobs the caller may cancel now.

    Only unfinished jobs nobody cancelled yet count, and the library roles are asked once per
    library among them.

    Args:
        access: Library roles.
        jobs: The jobs.

    Returns:
        The IDs of those the caller may cancel.
    """
    waiting = [job for job in jobs if not job.finished and not job.cancel_requested]
    allowed = {
        library
        for library in {job.library for job in waiting}
        if await access.allows(library, Access.CONTRIBUTE)
    }
    return {job.id for job in waiting if job.library in allowed}
