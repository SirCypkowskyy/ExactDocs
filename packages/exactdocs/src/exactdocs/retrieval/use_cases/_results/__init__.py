"""Search results: the hit of a chunk, article groups, reranking and the size of the text."""

from exactdocs.retrieval.use_cases._results._budget import text_budget
from exactdocs.retrieval.use_cases._results._hits import article_groups, leading_hit
from exactdocs.retrieval.use_cases._results._rerank import pick_reranker, reorder, weak_match

__all__ = ["article_groups", "leading_hit", "pick_reranker", "reorder", "text_budget", "weak_match"]
