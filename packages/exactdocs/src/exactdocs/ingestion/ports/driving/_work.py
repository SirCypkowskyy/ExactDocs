"""What the job worker, other domains and ingestion's own jobs and schedules ask."""

from typing import Protocol

from exactdocs.ingestion.dtos import (
    EnqueueJobCommand,
    JobSummary,
    LibrariesInSyncStates,
    QueuedEmbedding,
    QueueEmbeddingCommand,
    RemovalResult,
    RemoveLibraryCommand,
    RemoveVersionCommand,
    ScheduledChecks,
    SyncedLibrary,
    SyncLibraryCommand,
    SyncStatesQuery,
)
from exactdocs.ingestion.models import RemoteRefs, VersionOrigin
from exactdocs.ingestion.ports.driven import LiveJobs


class EnqueueJob(Protocol):
    """Queue a job; raises ``UnknownJobKindError`` when no handler is registered for its kind."""

    async def __call__(self, command: EnqueueJobCommand) -> JobSummary:
        """Run the use case.

        Args:
            command: The job's kind, library and version.

        Returns:
            The queued job.
        """
        ...


class ListLibrariesInSyncStates(Protocol):
    """Name the readable libraries whose newest ``import`` or ``refresh`` job is in given states."""

    async def __call__(self, query: SyncStatesQuery) -> LibrariesInSyncStates:
        """Run the use case.

        Args:
            query: The states.

        Returns:
            The libraries, case-folded.
        """
        ...


class RecoverJobs(Protocol):
    """On start: clean up after interrupted jobs and hand every queued job to the runner."""

    async def __call__(self, *, resuming: LiveJobs | None = None) -> None:
        """Run the hook of each ``running`` job, queue it again, then submit the queued jobs.

        Jobs whose ID ``resuming`` answers are left as they are: the runner already has them and
        resumes them from their last durable step. So is a job that ended meanwhile.

        Args:
            resuming: Asked for those IDs once the running jobs are read; ``None``: no job.
        """
        ...


class SubmitQueuedJobs(Protocol):
    """Hand every queued job to the runner again (it ignores the ones it already has)."""

    async def __call__(self) -> None:
        """Run the use case."""
        ...


class RunJob(Protocol):
    """Run one job to its end: a queued one, or one that was running when the app stopped."""

    async def __call__(self, job_id: str, /) -> None:
        """Do nothing for a job that is unknown or already finished.

        The caller makes sure that no other job of the library runs meanwhile. A job found
        ``running`` is resumed: its recovery hook runs, its progress starts over and its
        handler's completed durable steps (``Checkpoints``) are not done again.

        Args:
            job_id: The job's ID.
        """
        ...


class RunNextJob(Protocol):
    """Run the next job that may run to its end, or do nothing."""

    async def __call__(self) -> bool:
        """Return whether a job ran (``False``: nothing was waiting).

        Returns:
            True when a job ran, whether it succeeded or failed.
        """
        ...


class RemoveVersion(Protocol):
    """Remove a version from every surface and queue the job that frees its content.

    Raises ``LibraryNotFoundError`` / ``VersionNotFoundError`` (catalog) and
    ``ImportInProgressError`` when an import of that version is queued or running: removal
    refuses, it never cancels a job. Removing the last version leaves the library without
    versions; removing the default version moves the default to the next best one.
    """

    async def __call__(self, command: RemoveVersionCommand) -> RemovalResult:
        """Run the use case.

        Args:
            command: The library and the version to remove.

        Returns:
            What was removed, the default version now and the queued collection job.
        """
        ...


class RemoveLibrary(Protocol):
    """Remove a library and all its versions, and queue the job that frees their content.

    Raises ``LibraryNotFoundError`` and ``ImportInProgressError`` when any import of the library
    is queued or running.
    """

    async def __call__(self, command: RemoveLibraryCommand) -> RemovalResult:
        """Run the use case.

        Args:
            command: The library to remove.

        Returns:
            What was removed, the default version now and the queued collection job.
        """
        ...


class SyncLibraryFromRefs(Protocol):
    """``SyncLibrary``, optionally from the refs the remote advertised a moment ago.

    The scheduled check lists the refs for its tags and hands them on, so the remote is asked
    once; ``None`` asks it. ``SyncLibraryUseCase`` implements both ports.
    """

    async def __call__(
        self,
        command: SyncLibraryCommand,
        *,
        refs: RemoteRefs | None = None,
        scheduled: bool = False,
        origin: VersionOrigin = VersionOrigin.MANUAL,
    ) -> SyncedLibrary:
        """Run the use case.

        Args:
            command: The library to sync.
            refs: The refs the remote advertised; ``None`` lists them now.
            scheduled: The scheduled check asks: a sync a person cancelled is not redone.
            origin: ``auto`` when the instance syncs on its own (a scheduled check implies it):
                the jobs say so and name no person.

        Returns:
            What happened to each version.
        """
        ...


class RunScheduledChecks(Protocol):
    """One tick of the schedule: check every library that is due (the clock decides).

    For each one, the remote is asked for its refs once: new matching tags are queued as
    ``auto`` imports, ``auto`` versions beyond ``keep_last`` removed, and with
    ``sync_branches`` the branches re-synced. What a library's check could not do is recorded on
    its schedule (``last_error``) and never stops the others. A tick that starts while another
    runs does nothing.
    """

    async def __call__(self) -> ScheduledChecks:
        """Run the use case.

        Returns:
            The libraries checked, the imports queued and the versions removed.
        """
        ...


class SwitchSchedule(Protocol):
    """Turn the scheduled check's tick on when any library has a schedule, off otherwise."""

    async def __call__(self) -> None:
        """Run the use case."""
        ...


class QueueEmbedding(Protocol):
    """Queue an ``embed`` job for each version the embedding model has not fully embedded.

    A version that already has a queued ``embed`` job gets no second one. Nothing is queued when
    no embedding model is configured, nor for a library with AI off. Called on start, after each
    import and when a job creates the space of a new model.
    """

    async def __call__(self, command: QueueEmbeddingCommand) -> QueuedEmbedding:
        """Run the use case.

        Args:
            command: Every library, or one.

        Returns:
            How many jobs were queued.
        """
        ...
