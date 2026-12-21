"""What fastembed says about one of its models."""

from dataclasses import dataclass

from exactdocs.retrieval.models import ModelRole


@dataclass(frozen=True, slots=True, kw_only=True)
class LocalModelInfo:
    """What fastembed says about one of its models."""

    model: str
    """Its name, as fastembed lists it."""
    role: ModelRole
    """``embedding`` (a ``TextEmbedding``) or ``reranker`` (a ``TextCrossEncoder``)."""
    repository: str | None
    """Its repository on the Hugging Face Hub; ``None`` for one served from elsewhere."""
    files: tuple[str, ...]
    """Its ONNX file and the files beside it, relative to the repository."""
    dimensions: int | None
    """An embedding model's vector size."""
    size_mb: int
    """Its approximate download size."""
