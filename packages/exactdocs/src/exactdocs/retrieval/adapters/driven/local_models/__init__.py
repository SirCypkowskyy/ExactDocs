"""Implements ``Embeddings`` and ``Reranker`` with models running in this process (#245).

The models are fastembed's ``TextEmbedding`` and ``TextCrossEncoder`` (the ``[local]`` extra), on
ONNX Runtime and the CPU. This module never imports fastembed: bootstrap's ``ModelFactory`` loads
the models from ``EXACTDOCS_MODELS_DIR`` and hands them over; here they are only called, through
the small structural types below. Every call runs on the factory's thread pool, which bounds how
many run at once, so the event loop never waits on a model. Nothing leaves the process.
"""

from exactdocs.retrieval.adapters.driven.local_models._embeddings import (
    LocalEmbeddingModels,
    LocalEmbeddings,
)
from exactdocs.retrieval.adapters.driven.local_models._loaded import (
    CrossEncoderModel,
    LocalEmbedder,
    TextEmbeddingModel,
)
from exactdocs.retrieval.adapters.driven.local_models._reranker import LocalReranker

__all__ = [
    "CrossEncoderModel",
    "LocalEmbedder",
    "LocalEmbeddingModels",
    "LocalEmbeddings",
    "LocalReranker",
    "TextEmbeddingModel",
]
