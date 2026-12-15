"""The embedding target, the space in use and the text that gets embedded."""

from exactdocs.retrieval.use_cases._embedding._input import embedding_text
from exactdocs.retrieval.use_cases._embedding._spaces import current_space
from exactdocs.retrieval.use_cases._embedding._target import EmbeddingTarget

__all__ = ["EmbeddingTarget", "current_space", "embedding_text"]
