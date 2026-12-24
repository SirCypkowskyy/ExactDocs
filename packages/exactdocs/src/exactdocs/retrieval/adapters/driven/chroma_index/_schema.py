"""What a space's collection is made with."""

from exactdocs.retrieval.constants._vector_databases import (
    CHROMA_COSINE,
)
from exactdocs.retrieval.models import (
    VectorMetric,
)


def space_name(metric: VectorMetric) -> str:
    """Map a space's metric to Chroma's distance.

    Args:
        metric: The space's metric.

    Returns:
        Chroma's name for it.
    """
    match metric:
        case VectorMetric.COSINE:
            return CHROMA_COSINE
