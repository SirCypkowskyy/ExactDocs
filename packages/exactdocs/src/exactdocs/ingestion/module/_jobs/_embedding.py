"""The ``embed`` job and the embedding queued after the jobs that store chunks."""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Self

from exactdocs.ingestion.kinds import EMBED_AFTER_KINDS, JobKind
from exactdocs.ingestion.module._absent._inline_steps import InlineSteps
from exactdocs.ingestion.ports.driven import (
    Checkpoints,
    JobHandler,
    JobRepository,
    JobRunner,
    VersionEmbedder,
)
from exactdocs.ingestion.ports.driving import QueueEmbedding
from exactdocs.ingestion.use_cases import (
    EmbedAfterJob,
    EmbeddingQueue,
    EmbedVersionUseCase,
    QueueEmbeddingUseCase,
    StopOnCancel,
)
from exactdocs_kernel import Clock


@dataclass(frozen=True, slots=True, kw_only=True)
class Embedding:
    """The handlers of every job kind with embedding added, and the port that queues it."""

    handlers: Mapping[JobKind, JobHandler]
    """What runs each job kind: those given, wrapped to queue embedding, and ``embed``."""
    queue_embedding: QueueEmbedding
    """Queues the ``embed`` jobs of the versions not fully embedded."""

    @classmethod
    def build(
        cls,
        *,
        jobs: JobRepository,
        runner: JobRunner,
        clock: Clock,
        embedder: VersionEmbedder | None,
        checkpoints: Checkpoints | None,
        handlers: Mapping[JobKind, JobHandler],
    ) -> Self:
        """Add embedding to the handlers when there is an embedder.

        Jobs that store chunks enqueue embedding afterwards, and the ``embed`` job makes each
        batch a durable step.

        Args:
            jobs: Where jobs are stored.
            runner: What runs queued jobs.
            clock: Tells the time.
            embedder: Embeds versions; None: no ``embed`` job, the handlers stay as given.
            checkpoints: Makes the ``embed`` job's batches durable steps.
            handlers: What runs each job kind so far.

        Returns:
            The handlers and the queueing port.
        """
        if embedder is None:
            return cls(handlers=handlers, queue_embedding=QueueEmbeddingUseCase(queue=None))
        embedding = EmbeddingQueue(jobs=jobs, runner=runner, clock=clock, embedder=embedder)
        return cls(
            handlers={
                **{
                    kind: EmbedAfterJob(inner=handler, queue=embedding)
                    if kind in EMBED_AFTER_KINDS
                    else handler
                    for kind, handler in handlers.items()
                },
                JobKind.EMBED: EmbedVersionUseCase(
                    embedder=embedder,
                    queue=embedding,
                    # A cancelled job stops before its next batch; the batches done are kept.
                    checkpoints=StopOnCancel(inner=checkpoints or InlineSteps()),
                ),
            },
            queue_embedding=QueueEmbeddingUseCase(queue=embedding),
        )
