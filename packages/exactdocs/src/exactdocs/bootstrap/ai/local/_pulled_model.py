"""What ``exactdocs models pull`` records about a model it stored."""

from dataclasses import dataclass

from exactdocs.retrieval.models import ModelRole


@dataclass(frozen=True, slots=True, kw_only=True)
class PulledModel:
    """What ``exactdocs models pull`` recorded about a model it stored (its marker file)."""

    model: str
    """The model's name, as fastembed lists it."""
    role: ModelRole
    """``embedding`` or ``reranker``."""
    dimensions: int | None = None
    """An embedding model's vector size."""
    revision: str | None = None
    """The Hub commit it was pulled at (``None`` in a marker from before revisions were kept)."""
