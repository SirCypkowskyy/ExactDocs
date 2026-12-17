"""Errors about jobs: finding one, cancelling it, its kind, its progress and its statistics."""

from collections.abc import Sequence

from exactdocs.ingestion.constants import UNKNOWN_KIND_ERROR
from exactdocs_kernel import ConflictError, DomainError, NotFoundError, ValidationError


class JobNotFoundError(NotFoundError):
    """No job with this ID exists."""

    def __init__(self, job_id: str) -> None:
        """Name the job that does not exist.

        Args:
            job_id: The job ID as given.
        """
        super().__init__(f"job {job_id!r} does not exist")
        self.job_id = job_id


class JobFinishedError(ConflictError):
    """A job that has ended (succeeded, failed or cancelled) cannot be cancelled."""

    code = "job_finished"

    def __init__(self, job_id: str, state: str) -> None:
        """Name the job and the state it ended in.

        Args:
            job_id: The job ID.
            state: The state it is in: ``succeeded``, ``failed`` or ``cancelled``.
        """
        super().__init__(
            f"job {job_id!r} is {state}: only a queued or running job can be cancelled"
        )
        self.job_id, self.job_state = job_id, str(state)


class JobCancelledError(DomainError):
    """Raised inside a running job at its next step boundary once someone cancelled it."""

    code = "job_cancelled"

    def __init__(self, job_id: str) -> None:
        """Name the job that stops.

        Args:
            job_id: The job ID.
        """
        super().__init__(f"job {job_id!r} was cancelled")
        self.job_id = job_id


class UnknownJobKindError(ValidationError):
    """Nothing is registered to run jobs of this kind."""

    def __init__(self, kind: str) -> None:
        """Name the kind nothing runs.

        Args:
            kind: The job kind.
        """
        super().__init__(f"unknown job kind {kind!r}")
        self.kind = kind

    def recovery_failure(self) -> tuple[str, str]:
        """Describe a job left running after its release disappeared.

        Returns:
            The stored failure message and its code.
        """
        return f"{self}: a newer release started it and is gone", UNKNOWN_KIND_ERROR


class InvalidProgressError(ValidationError):
    """Progress that is negative or past its total."""

    def __init__(self, done: int, total: int) -> None:
        """Name the progress that is out of range.

        Args:
            done: Units done.
            total: Units in all.
        """
        super().__init__(f"progress {done} of {total} is not valid")


class SyncFailedError(ValidationError):
    """The remote could not be read during a sync: why (``code``), plus the jobs that say so.

    ``code`` is the sync's own (``repo_unreachable``, ``auth_failed``...), the one the failed
    jobs record too; ``cause_code`` is the finer code of the git error behind it.
    """

    def __init__(self, cause: DomainError, job_ids: Sequence[str], code: str) -> None:
        """Keep the cause's message and code, and list the jobs that recorded the failure.

        Args:
            cause: The git error the sync ran into.
            job_ids: The failed jobs recorded for it; may be empty.
            code: The sync's own error code (``repo_unreachable``, ``auth_failed``...).
        """
        jobs = f" (failed jobs recorded: {', '.join(job_ids)})" if job_ids else ""
        super().__init__(f"{cause}{jobs}")
        self.code = code
        self.cause_code = cause.code
        self.job_ids = tuple(job_ids)


class InvalidStatsRangeError(ValidationError):
    """The days asked for job statistics are out of order or too many."""

    code = "invalid_range"

    def __init__(self, reason: str) -> None:
        """Say what is wrong with the range.

        Args:
            reason: Why the range is refused, for people.
        """
        super().__init__(reason)
