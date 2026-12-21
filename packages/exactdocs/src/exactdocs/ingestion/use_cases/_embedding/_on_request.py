"""Queue embedding on request."""

from dataclasses import dataclass

from exactdocs.ingestion.dtos import QueuedEmbedding, QueueEmbeddingCommand
from exactdocs.ingestion.use_cases._embedding._queue import EmbeddingQueue


@dataclass(frozen=True, slots=True, kw_only=True)
class QueueEmbeddingUseCase:
    """Implements ``ports.driving.QueueEmbedding``."""

    queue: EmbeddingQueue | None = None
    """Queues the jobs; ``None`` when this process embeds nothing."""

    async def __call__(self, command: QueueEmbeddingCommand) -> QueuedEmbedding:
        """Queue the ``embed`` jobs the library (or every library) needs.

        Args:
            command: Which library.

        Returns:
            How many jobs were queued.
        """
        if self.queue is None:
            return QueuedEmbedding(queued=0)
        queued = await self.queue(command.library, retry_cancelled=command.retry_cancelled)
        return QueuedEmbedding(queued=queued)
