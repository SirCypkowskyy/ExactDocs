"""Queue a job."""

from collections.abc import Mapping
from dataclasses import dataclass, field

from exactdocs.ingestion.dtos import EnqueueJobCommand, JobSummary
from exactdocs.ingestion.errors import UnknownJobKindError
from exactdocs.ingestion.kinds import JobKind
from exactdocs.ingestion.models import Job, VersionOrigin
from exactdocs.ingestion.ports.driven import JobHandler, JobRepository, JobRunner, Requester
from exactdocs.ingestion.use_cases._jobs._ids import new_job_id
from exactdocs.ingestion.use_cases._nobody import nobody
from exactdocs_kernel import Clock


@dataclass(frozen=True, slots=True, kw_only=True)
class EnqueueJobUseCase:
    """Implements ``ports.driving.EnqueueJob``."""

    jobs: JobRepository
    """Where jobs are stored."""
    clock: Clock
    """Tells the time."""
    handlers: Mapping[JobKind, JobHandler]
    """What runs each job kind; a kind not in it is refused."""
    runner: JobRunner
    """What runs queued jobs."""
    requester: Requester = field(default_factory=lambda: nobody)
    """Names the person whose request queues the job; an ``auto`` job names nobody."""

    async def __call__(self, command: EnqueueJobCommand) -> JobSummary:
        """Queue the job, recording who asked for it, and hand it to the runner.

        Args:
            command: The job's kind, library and version.

        Returns:
            The queued job.

        Raises:
            UnknownJobKindError: No handler runs jobs of that kind.
        """
        if command.kind not in JobKind or (kind := JobKind(command.kind)) not in self.handlers:
            raise UnknownJobKindError(command.kind)
        job = Job.queued(
            job_id=new_job_id(),
            kind=kind,
            library=command.library,
            version=command.version,
            commit_sha=command.commit_sha,
            ref_kind=command.ref_kind,
            origin=command.origin,
            created_by=None if command.origin is VersionOrigin.AUTO else await self.requester(),
            now=self.clock.now(),
        )
        await self.jobs.add(job)
        await self.runner.submit(job)
        return JobSummary.from_model(job)
