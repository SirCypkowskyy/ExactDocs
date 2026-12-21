"""One version's re-import inside a re-processing job."""

from dataclasses import dataclass, field

from exactdocs.ingestion.models import FileProblem, ProblemCode
from exactdocs.ingestion.ports.driven import JobProgress
from exactdocs.ingestion.use_cases._reprocessing._outcome import VersionOutcome


@dataclass(slots=True, kw_only=True)  # conventions: allow-mutable-dataclass -- step counters
class OneVersion:
    """Implements ``ports.driven.JobProgress`` for one version's re-import, inside its step.

    The job counts versions, not files (as ``retag`` does), so a file report is not passed on.
    Chunk and parse counters go on from the versions before, live. Problems are kept for the step's
    result and reported after it, so a resumed job reports them again from the result.
    """

    progress: JobProgress
    """The job's progress."""
    ref: str
    """The version being re-imported."""
    before: VersionOutcome
    """The counters of the versions before this one."""
    chunked: int = 0
    """Articles of this version cut into chunks."""
    reused: int = 0
    """Articles of this version whose stored chunks were reused."""
    parsed: int = 0
    """Articles of this version parsed."""
    taken: int = 0
    """Articles of this version taken as stored."""
    problems: list[FileProblem] = field(default_factory=list)
    """This version's file problems."""

    async def report(self, *, done: int, total: int) -> None:
        """Ignore a file report: the job counts versions.

        Args:
            done: Files done.
            total: Files in all.
        """
        del done, total

    async def problem(self, path: str, code: ProblemCode, reason: str) -> None:
        """Keep a problem for the step's result, its reason prefixed with the ref.

        Args:
            path: The file's repository path.
            code: What kind of problem it is.
            reason: What happened.
        """
        self.problems.append(FileProblem(path=path, code=code, reason=f"{self.ref}: {reason}"))

    async def chunking(self, *, chunked: int, reused: int) -> None:
        """Keep the counts and pass the job's running totals on.

        Args:
            chunked: Articles of this version cut into chunks.
            reused: Articles of this version whose chunks were reused.
        """
        self.chunked, self.reused = chunked, reused
        await self.progress.chunking(
            chunked=self.before.chunked + chunked, reused=self.before.reused + reused
        )

    async def parsing(self, *, parsed: int, taken: int) -> None:
        """Keep the counts and pass the job's running totals on.

        Args:
            parsed: Articles of this version parsed.
            taken: Articles of this version taken as stored.
        """
        self.parsed, self.taken = parsed, taken
        await self.progress.parsing(
            parsed=self.before.parsed + parsed, taken=self.before.taken + taken
        )

    def outcome(self, failure: tuple[str, str] | None = None) -> VersionOutcome:
        """Make the step's result.

        Args:
            failure: ``(code, reason)`` when the version failed.

        Returns:
            The version's counters, problems and failure.
        """
        return VersionOutcome(
            chunked=self.chunked,
            reused=self.reused,
            parsed=self.parsed,
            taken=self.taken,
            problems=tuple(self.problems),
            failure=failure,
        )
