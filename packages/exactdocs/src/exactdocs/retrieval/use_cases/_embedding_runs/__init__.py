"""Embedding use cases: plan a version, embed its batches, finish a space and count what is left."""

from exactdocs.retrieval.use_cases._embedding_runs._batch import EmbedBatchUseCase
from exactdocs.retrieval.use_cases._embedding_runs._estimate import EstimateEmbeddingUseCase
from exactdocs.retrieval.use_cases._embedding_runs._finish import FinishEmbeddingUseCase
from exactdocs.retrieval.use_cases._embedding_runs._open_space import OpenEmbeddingSpaceUseCase
from exactdocs.retrieval.use_cases._embedding_runs._plan import PlanEmbeddingUseCase
from exactdocs.retrieval.use_cases._embedding_runs._progress import GetEmbeddingProgressUseCase
from exactdocs.retrieval.use_cases._embedding_runs._unembedded import ListUnembeddedVersionsUseCase

__all__ = [
    "EmbedBatchUseCase",
    "EstimateEmbeddingUseCase",
    "FinishEmbeddingUseCase",
    "GetEmbeddingProgressUseCase",
    "ListUnembeddedVersionsUseCase",
    "OpenEmbeddingSpaceUseCase",
    "PlanEmbeddingUseCase",
]
