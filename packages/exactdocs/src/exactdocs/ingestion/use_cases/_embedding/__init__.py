"""Embedding: the queue of versions to embed, and the jobs that fill and drain it."""

from exactdocs.ingestion.use_cases._embedding._after_job import EmbedAfterJob
from exactdocs.ingestion.use_cases._embedding._embed_version import EmbedVersionUseCase
from exactdocs.ingestion.use_cases._embedding._on_request import QueueEmbeddingUseCase
from exactdocs.ingestion.use_cases._embedding._queue import EmbeddingQueue

__all__ = ["EmbedAfterJob", "EmbedVersionUseCase", "EmbeddingQueue", "QueueEmbeddingUseCase"]
