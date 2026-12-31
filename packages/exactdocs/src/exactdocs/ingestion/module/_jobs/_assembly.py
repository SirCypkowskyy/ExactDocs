"""The job topic put together: one mapping of handlers, the queue over it, the reads."""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Self

from exactdocs.ingestion.kinds import JobKind
from exactdocs.ingestion.module._absent._fallbacks import Fallbacks
from exactdocs.ingestion.module._jobs._embedding import Embedding
from exactdocs.ingestion.module._jobs._reads import JobReads
from exactdocs.ingestion.module._jobs._running import JobRunning
from exactdocs.ingestion.ports.driven import (
    AccessPolicy,
    Checkpoints,
    JobHandler,
    JobRepository,
    RecoveryHook,
    Requester,
    VersionEmbedder,
)
from exactdocs_kernel import Clock


@dataclass(frozen=True, slots=True, kw_only=True)
class Jobs:
    """The job topic's ports, and the mapping of handlers the queue and the runners read."""

    handlers: dict[JobKind, JobHandler]
    """What runs each job kind; the module adds the ``push`` handler once it is built."""
    embedding: Embedding
    """The port that queues embedding."""
    running: JobRunning
    """The queue, the runners and the recovery."""
    reads: JobReads
    """Reading, listing and cancelling jobs."""

    @classmethod
    def build(
        cls,
        *,
        jobs: JobRepository,
        clock: Clock,
        fallbacks: Fallbacks,
        handlers: Mapping[JobKind, JobHandler],
        hooks: Mapping[JobKind, RecoveryHook],
        requester: Requester,
        embedder: VersionEmbedder | None,
        checkpoints: Checkpoints | None,
        access: AccessPolicy,
    ) -> Self:
        """Build the job topic over a mapping of its own, which the module may still extend.

        Args:
            jobs: Where jobs are stored.
            clock: Tells the time.
            fallbacks: The shared adapters; the runner is read here.
            handlers: What runs each job kind, as given to the module.
            hooks: What cleans up after an interrupted job, by kind.
            requester: Names the person whose request queues a job.
            embedder: Embeds versions; None: no ``embed`` job.
            checkpoints: Makes the ``embed`` job's batches durable steps.
            access: Library roles.

        Returns:
            The topic's ports and its mapping of handlers.
        """
        embedding = Embedding.build(
            jobs=jobs,
            runner=fallbacks.runner,
            clock=clock,
            embedder=embedder,
            checkpoints=checkpoints,
            handlers=handlers,
        )
        # The `push` handler needs the use cases built over `enqueue_job`: the module adds it to
        # this same mapping, which `enqueue_job` and the runners read when a job comes.
        kinds = dict(embedding.handlers)
        return cls(
            handlers=kinds,
            embedding=embedding,
            running=JobRunning.build(
                jobs=jobs,
                clock=clock,
                handlers=kinds,
                hooks=hooks,
                runner=fallbacks.runner,
                requester=requester,
            ),
            reads=JobReads.build(jobs=jobs, clock=clock, access=access, fallbacks=fallbacks),
        )
