"""The embedding target, the space in use and the text that gets embedded."""

from exactdocs.retrieval.use_cases._rules._embedding._spaces import current_space, embedding_text
from exactdocs.retrieval.use_cases._rules._embedding._target import EmbeddingTarget

__all__ = ["EmbeddingTarget", "current_space", "embedding_text"]
