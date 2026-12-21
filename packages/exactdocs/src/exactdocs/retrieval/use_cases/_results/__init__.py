"""Search results: the hit of a chunk, article groups, an answer's chunks and reranking."""

from exactdocs.retrieval.use_cases._results._chunks import chunks_of
from exactdocs.retrieval.use_cases._results._grouping import grouped
from exactdocs.retrieval.use_cases._results._hits import article_groups, leading_hit
from exactdocs.retrieval.use_cases._results._rerank import reorder, weak_match

__all__ = ["article_groups", "chunks_of", "grouped", "leading_hit", "reorder", "weak_match"]
