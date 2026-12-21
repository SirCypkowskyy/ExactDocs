"""Queueing jobs and running them: the queue, the runners and the recovery on start."""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Self

from exactdocs.ingestion.kinds import JobKind
from exactdocs.ingestion.ports.driven import (
    JobHandler,
    JobRepository,
    JobRunner,
    RecoveryHook,
    Requester,
)
from exactdocs.ingestion.ports.driving import (
    EnqueueJob,
    RecoverJobs,
    RunJob,
    RunNextJob,
    SubmitQueuedJobs,
)
from exactdocs.ingestion.use_cases import (
    EnqueueJobUseCase,
    RecoverJobsUseCase,
    RunJobUseCase,
    RunNextJobUseCase,
    SubmitQueuedJobsUseCase,
)
from exactdocs_kernel import Clock


@dataclass(frozen=True, slots=True, kw_only=True)
class JobRunning:
    """The ports that queue jobs, run them and recover them."""

    enqueue_job: EnqueueJob
    """Queues a job of a registered kind."""
    run_job: RunJob
    """Runs one job to its end."""
    run_next_job: RunNextJob
    """Runs the next job that may run, if any."""
    recover_jobs: RecoverJobs
    """On start: cleans up after interrupted jobs and hands the queued ones to the runner."""
    submit_queued_jobs: SubmitQueuedJobs
    """Hands every queued job to the runner again."""

    @classmethod
    def build(
        cls,
        *,
        jobs: JobRepository,
        clock: Clock,
        handlers: Mapping[JobKind, JobHandler],
        hooks: Mapping[JobKind, RecoveryHook],
        runner: JobRunner,
        requester: Requester,
    ) -> Self:
        """Build the queue and the runners over one mapping of handlers.

        The queue and the runners read ``handlers`` when a job comes, so a handler added to
        it later is found too.

        Args:
            jobs: Where jobs are stored.
            clock: Tells the time.
            handlers: What runs each job kind.
            hooks: What cleans up after an interrupted job, by kind.
            runner: What runs queued jobs.
            requester: Names the person whose request queues a job.

        Returns:
            The ports.
        """
        return cls(
            enqueue_job=EnqueueJobUseCase(
                jobs=jobs, clock=clock, handlers=handlers, runner=runner, requester=requester
            ),
            run_job=RunJobUseCase(jobs=jobs, clock=clock, handlers=handlers, hooks=hooks),
            run_next_job=RunNextJobUseCase(jobs=jobs, clock=clock, handlers=handlers),
            recover_jobs=RecoverJobsUseCase(jobs=jobs, clock=clock, hooks=hooks, runner=runner),
            submit_queued_jobs=SubmitQueuedJobsUseCase(jobs=jobs, runner=runner),
        )
