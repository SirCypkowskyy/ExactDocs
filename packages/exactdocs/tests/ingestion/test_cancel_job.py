"""Cancelling a job (#432): who may, which jobs, and what a cancelled job becomes."""

from collections.abc import Collection
from datetime import UTC, datetime
from typing import Any, cast

import pytest

from cancelling import WHO, Canceller, run_job
from exactdocs.ingestion.adapters.driven.memory import InMemoryJobRepository
from exactdocs.ingestion.dtos import CancelJobCommand, GetJobQuery, ListLibraryJobsQuery
from exactdocs.ingestion.errors import (
    JobFinishedError,
    JobNotFoundError,
    LibraryAccessDeniedError,
)
from exactdocs.ingestion.kinds import JobKind, JobState
from exactdocs.ingestion.models import Job, JobId, RefKind
from exactdocs.ingestion.ports.driven import JobProgress
from exactdocs.ingestion.use_cases import (
    CancelJobUseCase,
    CollectGarbageUseCase,
    GetJobUseCase,
    ListLibraryJobsUseCase,
    PushJobUseCase,
    RecoverJobsUseCase,
    RunJobUseCase,
    StopOnCancel,
)
from exactdocs.ingestion.use_cases._jobs._execution._no_checkpoints import NoCheckpoints
from exactdocs_kernel import SystemClock
from library_access import FakeAccess

LIB = "/acme/docs"
T0 = datetime(2026, 11, 20, 12, 0, tzinfo=UTC)


def queued(job_id: str = "j1", version: str = "v1") -> Job:
    return Job.queued(
        job_id=JobId(job_id), kind=JobKind.IMPORT, library=LIB, version=version, now=T0
    )


def cancel_use_case(jobs: InMemoryJobRepository, role: str | None = "contributor"):
    return CancelJobUseCase(jobs=jobs, clock=SystemClock(), access=FakeAccess(role=role))


async def test_a_queued_job_is_cancelled_at_once_and_never_starts() -> None:
    jobs = InMemoryJobRepository()
    await jobs.add(queued())

    answer = await cancel_use_case(jobs)(CancelJobCommand(job_id="j1", by=WHO))
    ran: list[str] = []

    async def handler(job: Job, progress: JobProgress, /) -> None:
        del progress
        ran.append(job.id)

    await RunJobUseCase(
        jobs=jobs, clock=SystemClock(), handlers={JobKind.IMPORT: handler}, hooks={}
    )("j1")

    assert (answer.state, answer.cancelled_by) == (JobState.CANCELLED, WHO)
    assert answer.cancelled_at is not None
    assert ran == []
    stored = await jobs.get(JobId("j1"))
    assert stored is not None
    assert (stored.state, stored.started_at) == (JobState.CANCELLED, None)


async def test_a_running_job_is_flagged_and_asking_again_answers_the_same() -> None:
    jobs = InMemoryJobRepository()
    await jobs.add(queued().started(T0))
    cancel = cancel_use_case(jobs)

    first = await cancel(CancelJobCommand(job_id="j1", by=WHO))
    second = await cancel(CancelJobCommand(job_id="j1", by="bob"))

    assert (first.state, first.cancelled_by) == (JobState.RUNNING, WHO)
    assert second == first


@pytest.mark.parametrize("state", ["succeeded", "failed", "cancelled"])
async def test_a_finished_job_is_refused_with_its_state(state: str) -> None:
    jobs = InMemoryJobRepository()
    job = queued()
    ended = {
        "succeeded": job.started(T0).succeeded(T0),
        "failed": job.started(T0).failed("boom", T0),
        "cancelled": job.cancelling(WHO, T0),
    }[state]
    await jobs.add(ended)

    with pytest.raises(JobFinishedError) as refused:
        await cancel_use_case(jobs)(CancelJobCommand(job_id="j1", by=WHO))

    assert refused.value.job_state == state


async def test_a_viewer_may_not_cancel_and_a_hidden_job_does_not_exist() -> None:
    jobs = InMemoryJobRepository()
    await jobs.add(queued())

    with pytest.raises(LibraryAccessDeniedError):
        await cancel_use_case(jobs, role="viewer")(CancelJobCommand(job_id="j1", by=WHO))
    with pytest.raises(JobNotFoundError):
        await cancel_use_case(jobs, role=None)(CancelJobCommand(job_id="j1", by=WHO))
    with pytest.raises(JobNotFoundError):
        await cancel_use_case(jobs)(CancelJobCommand(job_id="nope", by=WHO))
    stored = await jobs.get(JobId("j1"))
    assert stored is not None
    assert stored.state is JobState.QUEUED


async def test_the_jobs_say_whether_the_caller_may_cancel_them() -> None:
    jobs = InMemoryJobRepository()
    await jobs.add(queued("j1", "v1"))
    await jobs.add(queued("j2", "v2").started(T0).succeeded(T0))

    contributor = FakeAccess(role="contributor")
    listed = await ListLibraryJobsUseCase(jobs=jobs, access=contributor)(
        ListLibraryJobsQuery(library=LIB)
    )
    viewer = FakeAccess(role="viewer")
    seen = await GetJobUseCase(jobs=jobs, access=viewer)(GetJobQuery(job_id="j1"))

    assert {job.id: job.cancellable for job in listed.jobs} == {"j1": True, "j2": False}
    assert not seen.cancellable


async def test_a_job_that_ends_before_its_next_step_ends_as_it_would_have() -> None:
    jobs = InMemoryJobRepository()
    cancel = Canceller(jobs, job_id="j1")

    async def handler(job: Job, progress: JobProgress, /) -> None:
        del job, progress
        await cancel()  # too late: no step boundary follows

    ended = await run_job(jobs, queued(), handler)

    assert (ended.state, ended.cancelled_by) == (JobState.SUCCEEDED, WHO)


async def test_every_step_after_the_cancellation_is_skipped() -> None:
    jobs = InMemoryJobRepository()
    cancel = Canceller(jobs, job_id="j1")
    ran: list[str] = []

    async def handler(job: Job, progress: JobProgress, /) -> None:
        del job, progress
        no_checkpoints = NoCheckpoints
        for steps in (StopOnCancel(inner=no_checkpoints()), no_checkpoints()):
            for name in ("one", "two"):

                async def step(name: str = name) -> None:
                    ran.append(name)
                    await cancel()

                await steps.step(name, step)

    ended = await run_job(jobs, queued(), handler)

    assert ran == ["one"]
    assert ended.state is JobState.CANCELLED


async def test_a_job_interrupted_while_it_was_being_cancelled_ends_cancelled() -> None:
    jobs = InMemoryJobRepository()
    await jobs.add(queued("j1", "v1").started(T0))
    await jobs.add(queued("j2", "v2").started(T0))
    await jobs.cancel(JobId("j1"), by=WHO, now=T0)
    await jobs.cancel(JobId("j2"), by=WHO, now=T0)
    cleaned: list[str] = []

    async def hook(job: Job, /) -> None:
        cleaned.append(job.id)

    class Runner:
        async def submit(self, job: Job) -> None:
            raise AssertionError(job)

    async def resuming() -> Collection[str]:
        return {"j2"}

    await RecoverJobsUseCase(
        jobs=jobs, clock=SystemClock(), hooks={JobKind.IMPORT: hook}, runner=Runner()
    )(resuming=resuming)
    await RunJobUseCase(jobs=jobs, clock=SystemClock(), handlers={}, hooks={JobKind.IMPORT: hook})(
        "j2"
    )

    assert cleaned == ["j1", "j2"]  # what each interrupted step left half done is discarded
    for job_id in ("j1", "j2"):
        stored = await jobs.get(JobId(job_id))
        assert stored is not None
        assert stored.state is JobState.CANCELLED


# ----------------------------------------------------- push and collect have no step to stop at


class _Cancelling:
    """What a push or a collection calls out to; the job is cancelled while it runs."""

    def __init__(self, cancel: Canceller) -> None:
        self.cancel = cancel
        self.calls = 0

    async def __call__(self, command: object, **options: object) -> None:  # SyncLibraryFromRefs
        del command, options
        self.calls += 1
        await self.cancel()

    async def collect(self, *, grace_seconds: int) -> None:  # Collector
        del grace_seconds
        self.calls += 1
        await self.cancel()


def _handler(kind: JobKind, work: _Cancelling):
    if kind == JobKind.PUSH:
        return PushJobUseCase(
            sync_library=cast("Any", work),
            sources=cast("Any", None),
            remote=cast("Any", None),
            vault=cast("Any", None),
            schedules=cast("Any", None),
            auto_imports=cast("Any", None),
        )
    return CollectGarbageUseCase(collectors=[cast("Any", work)])


def _of_kind(kind: JobKind) -> Job:
    pushed = kind == JobKind.PUSH
    return Job.queued(
        job_id=JobId("j1"),
        kind=kind,
        library=LIB,
        version="main" if pushed else None,
        ref_kind=RefKind.BRANCH if pushed else None,
        now=T0,
    )


@pytest.mark.parametrize("kind", [JobKind.PUSH, JobKind.COLLECT])
async def test_a_queued_push_or_collection_is_cancelled_and_never_runs(kind: JobKind) -> None:
    jobs = InMemoryJobRepository()
    await jobs.add(_of_kind(kind))
    work = _Cancelling(Canceller(jobs, job_id="j1"))

    await cancel_use_case(jobs)(CancelJobCommand(job_id="j1", by=WHO))
    run = RunJobUseCase(
        jobs=jobs, clock=SystemClock(), handlers={kind: _handler(kind, work)}, hooks={}
    )
    await run("j1")

    stored = await jobs.get(JobId("j1"))
    assert stored is not None
    assert (stored.state, stored.cancelled_by, work.calls) == (JobState.CANCELLED, WHO, 0)


@pytest.mark.parametrize("kind", [JobKind.PUSH, JobKind.COLLECT])
async def test_a_running_push_or_collection_finishes_and_says_who_asked(kind: JobKind) -> None:
    jobs = InMemoryJobRepository()
    work = _Cancelling(Canceller(jobs, job_id="j1"))

    ended = await run_job(jobs, _of_kind(kind), _handler(kind, work))

    assert work.calls == 1  # it ran to its end: it has no step boundary to stop at
    assert (ended.state, ended.cancelled_by) == (JobState.SUCCEEDED, WHO)
