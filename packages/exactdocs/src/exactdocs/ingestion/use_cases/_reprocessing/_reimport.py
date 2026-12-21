"""Re-import one version at the commit it serves."""

import logging
from dataclasses import replace

from exactdocs.ingestion.kinds import JobKind
from exactdocs.ingestion.models import ImportedRef, Job
from exactdocs.ingestion.ports.driven import JobHandler
from exactdocs.ingestion.use_cases._failures import describe_failure, failure_code
from exactdocs.ingestion.use_cases._reprocessing._one_version import OneVersion
from exactdocs.ingestion.use_cases._reprocessing._outcome import VersionOutcome

log = logging.getLogger(__name__)


async def reimport(
    importer: JobHandler, job: Job, current: ImportedRef, tracker: OneVersion
) -> VersionOutcome:
    """Re-import one version at the commit it serves; a failure is the outcome, not raised.

    Args:
        importer: The refresh importer.
        job: The library job.
        current: The version.
        tracker: The version's progress.

    Returns:
        The version's outcome.
    """
    one = replace(
        job,
        kind=JobKind.REFRESH,
        version=current.ref,
        commit_sha=current.commit_sha,  # where it is, never where its branch is now
        ref_kind=current.kind,
    )
    try:
        await importer(one, tracker)
    except Exception as error:
        log.warning("re-processing %s %s failed", job.library, current.ref, exc_info=True)
        return tracker.outcome((failure_code(error), describe_failure(error)))
    return tracker.outcome()
