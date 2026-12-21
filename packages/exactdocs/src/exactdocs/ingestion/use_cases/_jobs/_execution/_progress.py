"""The progress a running job reports, stored every so often."""

import time
from dataclasses import dataclass, field

from exactdocs.ingestion.constants import SAVE_EVERY_FILES, SAVE_EVERY_SECONDS
from exactdocs.ingestion.models import Job, ProblemCode
from exactdocs.ingestion.ports.driven import JobRepository


@dataclass(slots=True, kw_only=True)  # conventions: allow-mutable-dataclass -- job counters
class Progress:
    """Implements ``ports.driven.JobProgress``: keeps the latest job, stores it every so often.

    A job over thousands of files would otherwise rewrite its row (and its problem list) for
    each one. The first and the last report are always stored, and ``RunNextJob`` stores the end.
    """

    jobs: JobRepository
    """Where the job is stored."""
    job: Job
    """The job as it is now."""
    saved_done: int = 0
    """``done`` when the job was last stored."""
    reported: bool = False
    """Whether any progress was reported yet."""
    saved_at: float = field(default_factory=time.monotonic)
    """When the job was last stored (``time.monotonic``)."""

    async def chunking(self, *, chunked: int, reused: int) -> None:
        """Record the chunking counts; store the job if it is due.

        Args:
            chunked: Articles cut into chunks.
            reused: Articles whose stored chunks were reused.
        """
        self.job = self.job.chunking(chunked=chunked, reused=reused)
        await self._save_if_due()

    async def parsing(self, *, parsed: int, taken: int) -> None:
        """Record the parsing counts; store the job if it is due.

        Args:
            parsed: Articles parsed.
            taken: Articles taken as stored.
        """
        self.job = self.job.parsing(parsed=parsed, taken=taken)
        await self._save_if_due()

    async def report(self, *, done: int, total: int) -> None:
        """Record the progress; the first, the last and every ``SAVE_EVERY_FILES`` are stored.

        Args:
            done: How much is done.
            total: How much there is.
        """
        self.job = self.job.progressed(done=done, total=total)
        first, self.reported = not self.reported, True
        if first or done == total or done - self.saved_done >= SAVE_EVERY_FILES:
            await self._save()
        else:
            await self._save_if_due()

    async def problem(self, path: str, code: ProblemCode, reason: str) -> None:
        """Record a problem with a file; store the job if it is due.

        Args:
            path: The file's repository path.
            code: What kind of problem it is.
            reason: What happened, in words for users.
        """
        self.job = self.job.with_problem(path, code, reason)
        await self._save_if_due()

    async def _save_if_due(self) -> None:
        """Store the job when ``SAVE_EVERY_SECONDS`` have passed since it was last stored."""
        if time.monotonic() - self.saved_at >= SAVE_EVERY_SECONDS:
            await self._save()

    async def _save(self) -> None:
        """Store the job now."""
        self.saved_done, self.saved_at = self.job.done, time.monotonic()
        await self.jobs.save(self.job)
