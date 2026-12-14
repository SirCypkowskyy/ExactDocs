"""Pure rules the retrieval use cases apply, and the records only they read. No I/O."""

from exactdocs.retrieval.use_cases._rules._embedding import (
    EmbeddingTarget,
    current_space,
    embedding_text,
)
from exactdocs.retrieval.use_cases._rules._index_rows import (
    article_chunk_rows,
    chunk_id,
    index_entry,
)
from exactdocs.retrieval.use_cases._rules._languages import canonical_language, language_first
from exactdocs.retrieval.use_cases._rules._name_match import name_match, named_library, rank_matches
from exactdocs.retrieval.use_cases._rules._outline import outline
from exactdocs.retrieval.use_cases._rules._policy import (
    RoleBinding,
    allowed_modes,
    bind_role,
    caller_audience,
)
from exactdocs.retrieval.use_cases._rules._ranking import (
    article_groups,
    convex_fusion,
    convex_fusion_across_manifests,
    leading_hit,
    pick_reranker,
    reorder,
    text_budget,
    weak_match,
)
from exactdocs.retrieval.use_cases._rules._spend import (
    SpendHistorySpan,
    embedding_spend,
    estimated_usd,
    spend_entries,
)
from exactdocs.retrieval.use_cases._rules._text import SearchText, model_markdown, model_text

__all__ = [
    "EmbeddingTarget",
    "RoleBinding",
    "SearchText",
    "SpendHistorySpan",
    "allowed_modes",
    "article_chunk_rows",
    "article_groups",
    "bind_role",
    "caller_audience",
    "canonical_language",
    "chunk_id",
    "convex_fusion",
    "convex_fusion_across_manifests",
    "current_space",
    "embedding_spend",
    "embedding_text",
    "estimated_usd",
    "index_entry",
    "language_first",
    "leading_hit",
    "model_markdown",
    "model_text",
    "name_match",
    "named_library",
    "outline",
    "pick_reranker",
    "rank_matches",
    "reorder",
    "spend_entries",
    "text_budget",
    "weak_match",
]
