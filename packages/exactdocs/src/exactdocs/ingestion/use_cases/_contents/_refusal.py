"""Refuse a removal while the version is importing."""

from exactdocs.ingestion.errors import ImportInProgressError
from exactdocs.ingestion.kinds import IMPORT_KINDS, LIBRARY_KINDS
from exactdocs.ingestion.ports.driven import JobRepository


async def refuse_while_importing(jobs: JobRepository, library: str, version: str | None) -> None:
    """Raise ``ImportInProgressError`` when an import of the library (or version) is unfinished.

    Check, then remove. An import queued in between can only come from a sync (E9-01) and is
    queued as a ``refresh`` job: it fails at store time if the version is gone, and a removal
    that comes after the store deletes its pending manifest, so it cannot re-create the version.
    An ``import`` job for a library that was removed fails at store time (no library).

    Args:
        jobs: Where jobs are stored.
        library: The library ID.
        version: The version being removed; ``None`` for the whole library.

    Raises:
        ImportInProgressError: An import of it is queued or running.
    """
    for job in await jobs.list_unfinished_for_library(library):
        if (
            job.kind in LIBRARY_KINDS  # re-processes every version, this one too
            or (job.kind in IMPORT_KINDS and (version is None or job.version == version))
        ):
            raise ImportInProgressError(library, version)
