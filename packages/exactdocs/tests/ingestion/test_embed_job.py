"""RET-01: an ``embed`` job embeds one version in the background, a durable step per batch."""

from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime

import pytest

from cancelling import WHO, Canceller, run_job
from exactdocs.ingestion.adapters.driven.memory import InMemoryCheckpoints, InMemoryJobRepository
from exactdocs.ingestion.constants import (
    EMBED_ATTEMPTS,
    EMBED_RETRY_SECONDS,
)
from exactdocs.ingestion.dtos import (
    CancelJobCommand,
    EnqueueJobCommand,
    GetJobQuery,
    QueueEmbeddingCommand,
)
from exactdocs.ingestion.errors import EmbeddingUnavailableError, UnknownJobKindError
from exactdocs.ingestion.kinds import JobKind
from exactdocs.ingestion.models import (
    EmbeddedBatch,
    EmbedPlan,
    Job,
    JobId,
    JobState,
    ProblemCode,
    VersionOrigin,
    VersionToEmbed,
)
from exactdocs.ingestion.module import IngestionModule
from exactdocs.ingestion.ports.driven import JobProgress
from exactdocs.ingestion.use_cases import (
    EmbedAfterJob,
    EmbeddingQueue,
    EmbedVersionUseCase,
    StopOnCancel,
)
from unfinished_jobs import UnfinishedOnly, finished_imports

T0 = datetime(2026, 11, 7, 12, 0, tzinfo=UTC)
LIB = "/acme/payments"


class Killed(BaseException):
    """The process died in the middle of a step."""


class Clock:
    def now(self) -> datetime:
        return T0


@dataclass(slots=True)
class Runner:
    submitted: list[Job] = field(default_factory=list)

    async def submit(self, job: Job) -> None:
        self.submitted.append(job)


@dataclass(slots=True)
class Embedder:
    """A ``VersionEmbedder`` over ``missing`` chunks per version, ``batch`` per call."""

    missing: dict[tuple[str, str], int] = field(default_factory=dict)
    batch: int = 2
    created: bool = False
    skipped: str | None = None
    kill_at_batch: int | None = None
    embedded_elsewhere: dict[int, int] = field(default_factory=dict)
    """Chunks another job (a library sharing files) embeds before batch ``n``."""
    batches: int = 0
    finished: list[int] = field(default_factory=list)
    planned: list[tuple[str, str]] = field(default_factory=list)
    on_batch: Callable[[], Awaitable[None]] | None = None

    async def plan(self, library: str, ref: str) -> EmbedPlan:
        self.planned.append((library, ref))
        if self.skipped is not None:
            return EmbedPlan(space_id=None, manifest_id=None, missing=0, created=False,
                             skipped=self.skipped)  # fmt: skip
        return EmbedPlan(
            space_id=7,
            manifest_id=f"{library}@{ref}",
            missing=self.missing[library, ref],
            created=self.created,
            skipped=None,
        )

    async def embed_batch(self, library: str, ref: str, plan: EmbedPlan) -> EmbeddedBatch:
        assert plan.space_id == 7
        self.batches += 1
        if self.batches == self.kill_at_batch:
            raise Killed
        self.missing[library, ref] -= self.embedded_elsewhere.get(self.batches, 0)
        done = min(self.batch, self.missing[library, ref])
        self.missing[library, ref] -= done
        if self.on_batch is not None:
            await self.on_batch()
        left = self.missing[library, ref]
        return EmbeddedBatch(embedded=done, left=left, finished=left == 0)

    async def finish(self, plan: EmbedPlan) -> None:
        assert plan.space_id is not None
        self.finished.append(plan.space_id)

    async def unembedded(self, library: str | None) -> Sequence[VersionToEmbed]:
        return [
            VersionToEmbed(library=lib, ref=ref)
            for (lib, ref), left in sorted(self.missing.items())
            if left and library in {None, lib}
        ]


@dataclass(slots=True)
class Progress:
    reports: list[tuple[int, int]] = field(default_factory=list)
    reused: list[int] = field(default_factory=list)

    async def report(self, *, done: int, total: int) -> None:
        self.reports.append((done, total))

    async def problem(self, path: str, code: ProblemCode, reason: str) -> None:
        del path, code, reason

    async def chunking(self, *, chunked: int, reused: int) -> None:
        assert chunked == 0
        self.reused.append(reused)

    async def parsing(self, *, parsed: int, taken: int) -> None:
        del parsed, taken


def _job(
    kind: JobKind = JobKind.EMBED, ref: str | None = "v1", state: JobState = JobState.RUNNING
) -> Job:
    job = Job.queued(job_id=JobId(f"{kind}-{ref}"), kind=kind, library=LIB, version=ref, now=T0)
    return job if state is JobState.QUEUED else job.started(T0)


@dataclass(slots=True)
class World:
    embedder: Embedder
    jobs: InMemoryJobRepository = field(default_factory=InMemoryJobRepository)
    runner: Runner = field(default_factory=Runner)
    steps: InMemoryCheckpoints = field(default_factory=InMemoryCheckpoints)

    @property
    def queue(self) -> EmbeddingQueue:
        return EmbeddingQueue(
            jobs=self.jobs, runner=self.runner, clock=Clock(), embedder=self.embedder
        )

    def handler(self) -> EmbedVersionUseCase:
        return EmbedVersionUseCase(embedder=self.embedder, queue=self.queue, checkpoints=self.steps)


async def test_a_version_is_embedded_batch_by_batch_then_the_spaces_switch() -> None:
    world = World(Embedder(missing={(LIB, "v1"): 5}))
    progress = Progress()

    await world.handler()(_job(), progress)

    assert world.steps.ran == [
        "plan the embedding",
        "embed batch 1",
        "embed batch 2",
        "embed batch 3",
        "switch embedding spaces",
    ]
    assert world.embedder.finished == [7]
    assert progress.reports == [(0, 5), (2, 5), (4, 5), (5, 5)]


async def test_chunks_another_job_embedded_meanwhile_count_as_done_and_reused() -> None:
    # Another library shares files with this version and embeds 2 of its chunks during batch 2.
    world = World(Embedder(missing={(LIB, "v1"): 6}, embedded_elsewhere={2: 2}))
    progress = Progress()

    await world.handler()(_job(), progress)

    assert world.embedder.batches == 2  # 2 embedded, 2 found embedded, 2 embedded: none left
    assert progress.reports == [(0, 6), (2, 6), (6, 6)]  # a finished job is done == total
    assert progress.reused == [2]


async def test_a_job_stopped_before_the_end_reports_only_what_is_done() -> None:
    @dataclass(slots=True)
    class Stops(Embedder):
        """Stops after one batch, the way a library switched to AI off does."""

        async def embed_batch(self, library: str, ref: str, plan: EmbedPlan) -> EmbeddedBatch:
            batch = await Embedder.embed_batch(self, library, ref, plan)
            return EmbeddedBatch(embedded=batch.embedded, left=None, finished=True)

    world = World(Stops(missing={(LIB, "v1"): 5}))
    progress = Progress()

    await world.handler()(_job(), progress)

    assert progress.reports == [(0, 5), (2, 5)]
    assert progress.reused == []


async def test_a_killed_job_resumes_at_its_first_unfinished_batch() -> None:
    embedder = Embedder(missing={(LIB, "v1"): 6}, kill_at_batch=3)
    world = World(embedder)
    with pytest.raises(Killed):
        await world.handler()(_job(), Progress())

    world.steps = world.steps.resumed()
    embedder.kill_at_batch = None
    await world.handler()(_job(), Progress())

    assert world.steps.ran == ["embed batch 3", "switch embedding spaces"]
    assert embedder.batches == 4  # 1, 2, the killed 3, then 3 again: 1 and 2 were replayed
    assert embedder.planned == [(LIB, "v1")]
    assert embedder.missing[LIB, "v1"] == 0


async def test_a_skipped_plan_sends_nothing() -> None:
    world = World(Embedder(skipped="ai_off"))

    await world.handler()(_job(), Progress())

    assert world.steps.ran == ["plan the embedding"]
    assert (world.embedder.batches, world.embedder.finished) == (0, [])


async def test_a_new_space_queues_every_other_version_once() -> None:
    embedder = Embedder(missing={(LIB, "v1"): 1, (LIB, "v2"): 1, (LIB, "v3"): 1}, created=True)
    world = World(embedder)
    await world.jobs.add(_job(ref="v3", state=JobState.QUEUED))  # queued already

    await world.handler()(_job(), Progress())

    assert [(j.kind, j.version) for j in world.runner.submitted] == [(JobKind.EMBED, "v2")]
    assert "queue the other versions" in world.steps.ran


async def test_an_embedding_queued_already_is_found_among_the_unfinished_jobs() -> None:
    embedder = Embedder(missing={(LIB, "v1"): 1, (LIB, "v2"): 1})
    world = World(embedder, jobs=UnfinishedOnly.of(finished_imports(LIB, 500, version="v1")))
    await world.jobs.add(_job(ref="v1", state=JobState.QUEUED))

    queued = await world.queue(LIB)

    assert queued == 1
    assert [(j.kind, j.version) for j in world.runner.submitted] == [(JobKind.EMBED, "v2")]


async def test_a_running_embed_job_does_not_count_as_queued() -> None:
    world = World(Embedder(missing={(LIB, "v1"): 1}))
    await world.jobs.add(_job(ref="v1"))  # running, possibly for a model changed since

    queued = await world.queue(LIB)

    assert queued == 1


async def test_an_import_queues_the_embedding_of_its_library_when_it_succeeds() -> None:
    world = World(Embedder(missing={(LIB, "v1"): 1, ("/other/lib", "v1"): 1}))
    imported: list[str] = []

    async def importer(job: Job, progress: JobProgress, /) -> None:
        del progress
        imported.append(job.id)

    await EmbedAfterJob(inner=importer, queue=world.queue)(_job(JobKind.IMPORT), Progress())

    assert imported == [f"{JobKind.IMPORT}-v1"]
    assert [(j.library, j.version) for j in world.runner.submitted] == [(LIB, "v1")]
    # The instance queued it on its own (#512): automatic, and no person is named.
    assert [(j.origin, j.created_by) for j in world.runner.submitted] == [
        (VersionOrigin.AUTO, None)
    ]


async def test_a_failed_import_queues_nothing_and_a_failed_queue_fails_no_import() -> None:
    world = World(Embedder(missing={(LIB, "v1"): 1}))

    async def fails(job: Job, progress: JobProgress, /) -> None:
        del job, progress
        raise RuntimeError

    with pytest.raises(RuntimeError):
        await EmbedAfterJob(inner=fails, queue=world.queue)(_job(JobKind.IMPORT), Progress())
    assert world.runner.submitted == []

    class Broken(Embedder):
        async def unembedded(self, library: str | None) -> Sequence[VersionToEmbed]:
            raise RuntimeError(library)

    async def succeeds(job: Job, progress: JobProgress, /) -> None:
        del job, progress

    broken = World(Broken())
    await EmbedAfterJob(inner=succeeds, queue=broken.queue)(_job(JobKind.IMPORT), Progress())


async def test_the_module_runs_embed_jobs_and_embeds_after_imports_only_with_an_embedder(
    build_module: Callable[..., IngestionModule],
) -> None:
    imported: list[str] = []

    async def importer(job: Job, progress: JobProgress, /) -> None:
        del progress
        imported.append(job.library)

    without = build_module({JobKind.IMPORT: importer})
    assert (await without.queue_embedding(QueueEmbeddingCommand())).queued == 0
    with pytest.raises(UnknownJobKindError):
        await without.enqueue_job(EnqueueJobCommand(kind=JobKind.EMBED, library=LIB, version="v1"))

    embedder = Embedder(missing={(LIB, "v1"): 3})
    module = build_module({JobKind.IMPORT: importer}, embedder=embedder)
    job = await module.enqueue_job(EnqueueJobCommand(kind=JobKind.EMBED, library=LIB, version="v1"))
    assert await module.run_next_job()
    assert (await module.get_job(GetJobQuery(job_id=job.id))).state is JobState.SUCCEEDED
    assert embedder.missing[LIB, "v1"] == 0

    embedder.missing[LIB, "v2"] = 1
    await module.enqueue_job(EnqueueJobCommand(kind=JobKind.IMPORT, library=LIB, version="v2"))
    assert await module.run_next_job()  # the import, which queues the embedding of v2
    assert await module.run_next_job()  # the embedding
    assert imported == [LIB]
    assert embedder.missing[LIB, "v2"] == 0


@dataclass(slots=True)
class Flaky(Embedder):
    """Fails ``unavailable`` times as a model that does not answer for now, then embeds."""

    unavailable: int = 0

    async def embed_batch(self, library: str, ref: str, plan: EmbedPlan) -> EmbeddedBatch:
        if self.unavailable:
            self.unavailable -= 1
            reason = "embedding with corp:e5 failed: ModelHTTPError 429"
            raise EmbeddingUnavailableError(reason)
        return await Embedder.embed_batch(self, library, ref, plan)


async def test_a_batch_the_model_did_not_answer_is_tried_again_with_growing_waits() -> None:
    embedder = Flaky(missing={(LIB, "v1"): 1}, unavailable=EMBED_ATTEMPTS - 1)
    world = World(embedder)
    waits: list[float] = []

    async def sleep(seconds: float) -> None:
        waits.append(seconds)

    handler = EmbedVersionUseCase(
        embedder=embedder, queue=world.queue, checkpoints=world.steps, sleep=sleep
    )
    await handler(_job(), Progress())

    assert embedder.missing[LIB, "v1"] == 0
    assert waits == [EMBED_RETRY_SECONDS * 2**n for n in range(EMBED_ATTEMPTS - 1)]
    assert world.steps.ran.count("embed batch 1") == 1  # the tries are one step


async def test_a_model_that_never_answers_fails_the_job_after_a_bounded_number_of_tries() -> None:
    embedder = Flaky(missing={(LIB, "v1"): 1}, unavailable=EMBED_ATTEMPTS)
    world = World(embedder)

    async def sleep(seconds: float) -> None:
        del seconds

    handler = EmbedVersionUseCase(
        embedder=embedder, queue=world.queue, checkpoints=world.steps, sleep=sleep
    )
    with pytest.raises(EmbeddingUnavailableError):
        await handler(_job(), Progress())

    assert embedder.unavailable == 0
    assert embedder.finished == []


# ------------------------------------------------------------------ cancellation (#432)


async def test_a_cancelled_embedding_sends_no_batch_after_the_one_in_flight() -> None:
    world = World(Embedder(missing={(LIB, "v1"): 7}))
    world.embedder.on_batch = Canceller(world.jobs, job_id=f"{JobKind.EMBED}-v1")  # mid-batch 1
    handler = EmbedVersionUseCase(
        embedder=world.embedder, queue=world.queue, checkpoints=StopOnCancel(inner=world.steps)
    )

    ended = await run_job(world.jobs, _job(state=JobState.QUEUED), handler)

    assert world.embedder.batches == 1  # the batch in flight ended; no other was sent
    assert world.embedder.finished == []  # the spaces did not switch
    assert world.embedder.missing[LIB, "v1"] == 5  # its vectors are kept
    assert (ended.state, ended.cancelled_by, ended.done) == (JobState.CANCELLED, WHO, 2)


async def test_a_cancelled_embedding_is_queued_again_only_when_a_person_asks() -> None:
    world = World(Embedder(missing={(LIB, "v1"): 5, (LIB, "v2"): 1}))
    queued = _job(ref="v1", state=JobState.QUEUED)
    await world.jobs.add(queued)
    await world.jobs.cancel(queued.id, by=WHO, now=T0)

    by_the_upkeep = await world.queue(LIB)  # the start, the nightly upkeep
    by_a_person = await world.queue(LIB, retry_cancelled=True)  # an import, a new model

    assert (by_the_upkeep, by_a_person) == (1, 1)
    assert [j.version for j in world.runner.submitted] == ["v2", "v1"]


async def test_the_module_stops_a_cancelled_embedding_and_queues_it_again_when_asked(
    build_module: Callable[..., IngestionModule],
) -> None:
    embedder = Embedder(missing={(LIB, "v1"): 5})
    module = build_module(embedder=embedder)
    job = await module.enqueue_job(EnqueueJobCommand(kind=JobKind.EMBED, library=LIB, version="v1"))

    async def cancel() -> None:
        await module.cancel_job(CancelJobCommand(job_id=job.id, by=WHO))

    embedder.on_batch = cancel
    assert await module.run_next_job()
    embedder.on_batch = None

    ended = await module.get_job(GetJobQuery(job_id=job.id))
    assert (ended.state, ended.cancelled_by, ended.done) == (JobState.CANCELLED, WHO, 2)
    assert embedder.batches == 1
    skipped = await module.queue_embedding(QueueEmbeddingCommand(library=LIB))
    asked = await module.queue_embedding(QueueEmbeddingCommand(library=LIB, retry_cancelled=True))
    assert (skipped.queued, asked.queued) == (0, 1)
    assert await module.run_next_job()
    assert embedder.missing[LIB, "v1"] == 0
    assert embedder.batches == 3  # 2 more batches: the 2 chunks embedded first are not sent again
