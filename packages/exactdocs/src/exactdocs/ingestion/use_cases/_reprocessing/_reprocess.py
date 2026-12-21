"""Re-import every version of a library with its new settings."""

from dataclasses import dataclass, field
from functools import partial

from exactdocs.ingestion.errors import ReprocessFailedError
from exactdocs.ingestion.models import ImportedRef, Job
from exactdocs.ingestion.ports.driven import Checkpoints, JobHandler, JobProgress, LibrarySources
from exactdocs.ingestion.use_cases._jobs._execution._no_checkpoints import NoCheckpoints
from exactdocs.ingestion.use_cases._reprocessing._one_version import OneVersion
from exactdocs.ingestion.use_cases._reprocessing._outcome import VersionOutcome
from exactdocs.ingestion.use_cases._reprocessing._reimport import reimport
from exactdocs.ingestion.use_cases._reprocessing._versions import library_versions


@dataclass(frozen=True, slots=True, kw_only=True)
class ReprocessLibraryUseCase:
    """Implements ``ports.driven.JobHandler`` for ``JobKind.REPROCESS``.

    Re-imports each version of the library at the commit it serves (``done`` / ``total`` count
    versions), with the library's settings
    as they are now: the refresh importer fetches the commit, reuses the chunks of every blob
    chunked before and activates the new manifest in place of the old one, so each version
    switches at once. A version that fails keeps what it served and the others go on; the job
    then fails with every failure (``ReprocessFailedError``).

    Durable steps (``checkpoints``): the list of versions, then one step per version, in that
    order, so a resumed job takes the same versions in the same order and skips those it had
    finished (or failed). A version's re-import is one step, not the importer's own steps: the
    importer reads the library and its credential before its first step, so a version that
    failed there and succeeds on resume would take steps another version had recorded. A
    version killed halfway starts over (the recovery hook discards its pending manifest).
    ``importer`` must therefore not record steps of its own (give it no checkpoints).
    """

    sources: LibrarySources
    """Where a library's versions are read."""
    importer: JobHandler
    """The refresh importer, without checkpoints of its own."""
    checkpoints: Checkpoints = field(default_factory=NoCheckpoints)
    """Makes the job's steps durable."""

    async def __call__(self, job: Job, progress: JobProgress, /) -> None:
        """Re-import every version; raising fails the job.

        Args:
            job: The ``reprocess`` job.
            progress: Where the job reports, counting versions.

        Raises:
            ReprocessFailedError: Some versions could not be re-imported.
        """
        step = self.checkpoints.step
        versions = await step(
            "list the versions", partial(library_versions, self.sources, job.library)
        )
        await progress.report(done=0, total=len(versions))
        total = VersionOutcome()
        failures: list[tuple[str, str, str]] = []
        for done, current in enumerate(versions, 1):
            tracker = OneVersion(progress=progress, ref=current.ref, before=total)
            outcome = await step(
                f"re-import {current.ref}", partial(self._one, job, current, tracker)
            )
            total = total.plus(outcome)
            for problem in outcome.problems:
                await progress.problem(problem.path, problem.code, problem.reason)
            await progress.report(done=done, total=len(versions))
            await progress.chunking(chunked=total.chunked, reused=total.reused)
            await progress.parsing(parsed=total.parsed, taken=total.taken)
            if outcome.failure is not None:
                failures.append((current.ref, *outcome.failure))
        if failures:
            raise ReprocessFailedError(failures)

    async def _one(self, job: Job, current: ImportedRef, tracker: OneVersion) -> VersionOutcome:
        """Re-import one version, inside its durable step.

        Args:
            job: The ``reprocess`` job.
            current: The version.
            tracker: The version's progress.

        Returns:
            The version's outcome.
        """
        return await reimport(self.importer, job, current, tracker)
