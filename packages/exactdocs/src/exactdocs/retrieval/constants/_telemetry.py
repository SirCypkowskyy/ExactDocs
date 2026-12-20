"""OpenTelemetry names of retrieval: tracer, spans, attributes and metrics."""

from typing import Final

TRACER_NAME: Final[str] = "exactdocs.retrieval"
"""OpenTelemetry instrumentation scope of the search spans."""
SPAN_PREFIX: Final[str] = "retrieval."
"""Put before every search span's name: ``retrieval.search_docs.rank``."""
ATTRIBUTE_PREFIX: Final[str] = "exactdocs."
"""Put before every label of a search span: ``exactdocs.library``."""
MODE_ATTRIBUTE: Final[str] = "exactdocs.retrieval.mode"
"""The span attribute naming the retrieval mode (``bm25``)."""
QUERY_ATTRIBUTE: Final[str] = "exactdocs.query"
"""The span attribute holding the query text, set only when the operator opted in."""
SEARCH_DURATION_METRIC: Final[str] = "exactdocs.search.duration"
"""Histogram of how long searches and their stages took, by search, stage and mode."""
FALLBACKS_METRIC: Final[str] = "exactdocs.ai.fallbacks"
"""Counter of searches a cheaper mode answered, by mode and reason (no library, user or query)."""
FALLBACK_REASON_ATTRIBUTE: Final[str] = "exactdocs.fallback.reason"
"""The label of ``FALLBACKS_METRIC`` naming the reason (``llm_budget_reached``)."""
CACHE_HITS_METRIC: Final[str] = "exactdocs.ai.cache_hits"
"""Counter of searches whose LLM step a cache answered, by cache and mode (no library, user or
query)."""
CACHE_ATTRIBUTE: Final[str] = "exactdocs.cache"
"""The label of ``CACHE_HITS_METRIC`` naming the cache (``agentic_answer``, ``hyde_answer``)."""
SEARCH_ATTRIBUTE: Final[str] = "exactdocs.search"
"""The metric attribute naming the search (``search_docs``, ``query_docs``...)."""
STAGE_ATTRIBUTE: Final[str] = "exactdocs.search.stage"
"""The metric attribute naming the stage (``version``, ``rank``, ``chunks``) or ``total``."""
WHOLE_SEARCH: Final[str] = "total"
"""The stage of the measurement that covers a whole search."""
ERROR_TYPE_ATTRIBUTE: Final[str] = "error.type"
"""The metric attribute naming the exception class of a failed search (semantic conventions)."""
SEARCH_DURATION_BUCKETS: Final[tuple[float, ...]] = (
    0.001, 0.0025, 0.005, 0.01, 0.025, 0.05, 0.075, 0.1, 0.25, 0.5, 0.75, 1, 2.5, 5, 10,
)  # fmt: skip
"""Bucket bounds of the search duration histogram, in seconds (a stage can take a millisecond)."""
