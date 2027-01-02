"""Where jobs are stored, who queues and sees them, what runs them, and the scheduled checks."""

from collections.abc import Collection, Sequence
from datetime import datetime
from typing import Protocol

from exactdocs.ingestion.models import (
    Access,
    AutoSync,
    EmbeddedBatch,
    EmbedPlan,
    Job,
    JobId,
    Person,
    VersionToEmbed,
)
from exactdocs.ingestion.ports.driven._stored_jobs import StoredJobs


class JobRepository(StoredJobs, Protocol):
    """Persistence for jobs."""

    async def add(self, job: Job) -> None:
        """Store a new job.

        Raises ``VersionImportingError`` when it is an unfinished import of a (library, ref)
        that already has one, and ``PushQueuedError`` when it is a queued ``push`` of a
        (library, ref, ref kind) that already has one queued: the repository enforces both
        atomically.

        Args:
            job: The new job.
        """
        ...

    async def save(self, job: Job) -> None:
        """Replace the stored job that has the same ID, unless it is ``cancelled``.

        The cancellation fields (``cancelled_by``, ``cancelled_at``) are not written: only
        ``cancel`` sets them, so a running job's progress never wipes a cancellation out.

        Args:
            job: The job as it is now.
        """
        ...

    async def cancel(self, job_id: JobId, *, by: str | None, now: datetime) -> Job | None:
        """Atomically ask to cancel a queued or running job, once.

        A ``queued`` job becomes ``cancelled`` (``finished_at``, ``cancelled_by`` and
        ``cancelled_at`` set); a ``running`` one only gets ``cancelled_by`` and ``cancelled_at``
        and stops at its next step boundary. A finished job, or one already asked, is left as
        it is. ``save`` never changes these two fields, nor a ``cancelled`` job at all.

        Args:
            job_id: The job's ID.
            by: Who cancels it (a user name); ``None`` for the instance itself.
            now: The time of the request.

        Returns:
            The job as it is after the request, or ``None`` when no job has this ID.
        """
        ...

    async def delete_for(self, library: str, version: str | None = None) -> None:
        """Delete the library's jobs (only those of ``version`` when given). Not running ones.

        Args:
            library: The library ID.
            version: Only the jobs of this ref; ``None`` deletes every job of the library.
        """
        ...

    async def claim_next(self, now: datetime) -> Job | None:
        """Atomically start the oldest queued job whose library has no running job.

        Returns it in the ``running`` state with ``started_at`` set, or ``None`` when nothing
        may run. This is what keeps two jobs of one library from ever running together.

        Args:
            now: The time recorded as the job's ``started_at``.

        Returns:
            The started job, or ``None``.
        """
        ...


class Requester(Protocol):
    """Names the person whose request is being served, to record who queued a job."""

    async def __call__(self) -> Person | None:
        """Name the person of the current request.

        Returns:
            Their account, or ``None`` when no person asked (the instance's own work, a webhook,
            the command line).
        """
        ...


class JobRunner(Protocol):
    """Whatever runs queued jobs (a durable workflow engine), told about each new one."""

    async def submit(self, job: Job) -> None:
        """Hand over a job that was just queued; it runs when its library has no running job.

        Best effort, never raises: a job that cannot be handed over now stays queued and is
        handed over again when the runner starts (see ``RecoverJobs``).

        Args:
            job: The queued job.
        """
        ...


class VersionEmbedder(Protocol):
    """Embeds versions with the instance's embedding model (retrieval, in ingestion's words).

    Nothing of a library with AI off is ever sent: its plans are skipped.
    """

    async def plan(self, library: str, ref: str) -> EmbedPlan:
        """Pick the version's embedding space (a new model gets a new one) and count the gap.

        Args:
            library: The library ID.
            ref: The version.

        Returns:
            The plan; ``space_id`` is ``None`` when nothing is to be sent.
        """
        ...

    async def embed_batch(self, library: str, ref: str, plan: EmbedPlan) -> EmbeddedBatch:
        """Embed the next batch of the version's chunks that have no vector.

        Args:
            library: The library ID.
            ref: The version.
            plan: The job's plan.

        Returns:
            What it embedded, and whether the version is done.
        """
        ...

    async def finish(self, plan: EmbedPlan) -> None:
        """Switch to the plan's space once it covers every version, retiring the older ones.

        Args:
            plan: The job's plan.
        """
        ...

    async def unembedded(self, library: str | None) -> Sequence[VersionToEmbed]:
        """Name the versions not fully embedded (of one library, or all); none without a model.

        Args:
            library: Only this library's; every library's when ``None``.

        Returns:
            The versions.
        """
        ...


class AccessPolicy(Protocol):
    """Library roles: what the caller may do with a library (a bridge to identity)."""

    async def can_create(self, library: str | None = None) -> bool:
        """Tell whether the caller has the instance-wide library creation permission.

        Args:
            library: Proposed ID when known; None before one is available.

        Returns:
            Whether creation is permitted.
        """
        ...

    async def allows(self, library: str, access: Access) -> bool:
        """Tell whether the caller may do what ``access`` stands for with the library.

        Args:
            library: The library ID (``/owner/repo``), any case.
            access: The role the action needs.

        Returns:
            ``True`` when the caller's effective role on the library is that or higher.
        """
        ...

    async def readable(self, libraries: Collection[str]) -> frozenset[str]:
        """Return the libraries the caller may read.

        Args:
            libraries: Library IDs.

        Returns:
            The lower-case IDs among them the caller may read.
        """
        ...

    async def set_private(self, library: str, *, private: bool) -> None:
        """Say whether the library is private (a credential is stored for it).

        A role for every library leaves private libraries out (#577), so this is said before a
        credential is stored.

        Args:
            library: The library ID.
            private: Whether it is.
        """
        ...


class ScheduleSwitch(Protocol):
    """Turns the scheduled check's tick on or off: with no schedule, nothing is written."""

    async def turn(self, *, on: bool) -> None:
        """Make the tick run (``on``) or stop; best effort, never raises.

        The worker sets it again from the stored schedules when it starts.

        Args:
            on: True makes the tick run, False stops it.
        """
        ...


class AutoSyncStore(Protocol):
    """Where the libraries' scheduled checks are kept (``AutoSync``, one per library)."""

    async def get(self, library: str) -> AutoSync | None:
        """Return the library's schedule, or ``None`` when it is not checked on its own.

        Args:
            library: The library ID.

        Returns:
            The schedule, or ``None``.
        """
        ...

    async def save(self, auto_sync: AutoSync) -> None:
        """Store the schedule, replacing the library's earlier one.

        Args:
            auto_sync: The schedule.
        """
        ...

    async def record_check(self, read: AutoSync, checked: AutoSync) -> bool:
        """Store a check's result if the schedule is still the one it read; say whether it was.

        ``checked``'s ``checked_at`` and ``last_error`` are stored in one atomic step only when
        the stored ``revision`` and ``checked_at`` are ``read``'s: a schedule saved or removed
        meanwhile is left alone.

        Args:
            read: The schedule as the check read it.
            checked: The same schedule with the check's result.

        Returns:
            True when the result was stored.
        """
        ...

    async def delete(self, library: str) -> None:
        """Forget the library's schedule (nothing happens when it has none).

        Args:
            library: The library ID.
        """
        ...

    async def list_all(self) -> Sequence[AutoSync]:
        """Return every stored schedule, by library.

        Returns:
            The schedules.
        """
        ...
