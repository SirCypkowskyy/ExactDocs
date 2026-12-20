"""Embedding use cases: plan a version, embed its batches, finish a space and count what is left."""

from exactdocs.retrieval.use_cases._embedding._jobs._batch import EmbedBatchUseCase
from exactdocs.retrieval.use_cases._embedding._jobs._chunk_counts import CountVersionChunksUseCase
from exactdocs.retrieval.use_cases._embedding._jobs._estimate import EstimateEmbeddingUseCase
from exactdocs.retrieval.use_cases._embedding._jobs._finish import FinishEmbeddingUseCase
from exactdocs.retrieval.use_cases._embedding._jobs._open_space import OpenEmbeddingSpaceUseCase
from exactdocs.retrieval.use_cases._embedding._jobs._plan import PlanEmbeddingUseCase
from exactdocs.retrieval.use_cases._embedding._jobs._progress import GetEmbeddingProgressUseCase
from exactdocs.retrieval.use_cases._embedding._jobs._unembedded import ListUnembeddedVersionsUseCase

__all__ = [
    "CountVersionChunksUseCase",
    "EmbedBatchUseCase",
    "EstimateEmbeddingUseCase",
    "FinishEmbeddingUseCase",
    "GetEmbeddingProgressUseCase",
    "ListUnembeddedVersionsUseCase",
    "OpenEmbeddingSpaceUseCase",
    "PlanEmbeddingUseCase",
]
