"""What a retrieval pipeline is asked to search and what it answers."""

from dataclasses import dataclass, replace

from exactdocs.retrieval.constants import SEARCH_DOCS
from exactdocs.retrieval.models._index import EmbeddingSpace, SearchHit, TagFilter
from exactdocs.retrieval.models._search._cache import AgentCacheLookup
from exactdocs.retrieval.models._search._modes._fallback import FallbackReason
from exactdocs.retrieval.models._search._modes._kinds import RetrievalMode
from exactdocs.retrieval.models._search._overrides import LibraryAi
from exactdocs.retrieval.models._search._versions import SearchableVersion


@dataclass(frozen=True, slots=True, kw_only=True)
class PipelineRequest:
    """What a retrieval pipeline searches: one exact version, never another."""

    version: SearchableVersion
    """The exact version; every hit must come from its manifest."""
    query: str
    """The query text."""
    tag_filter: TagFilter
    """Which chunks may be returned, applied before ranking."""
    limit: int
    """How many hits to return at most."""
    rerank: bool
    """The best candidates are reranked after the pipeline: ``limit`` already counts the top N
    that the reranker reorders, so the pipeline need not rerank itself."""
    space: EmbeddingSpace | None = None
    """The embedding space a mode that searches vectors must search: the configured model's, which
    the caller checked covers ``version``. Never look up the active space instead: during a switch
    of models it is another model's. ``None`` when no embedding model resolves (BM25 modes)."""
    search: str = SEARCH_DOCS
    """The search this runs in (``search_docs``, ``query_docs``): names the spans of its stages."""
    caller: str | None = None
    """The account the search counts to (``ModeChoice.caller``): a paid call the pipeline makes
    (the query's embedding) is checked against and recorded to its budgets too."""
    library_ai: LibraryAi | None = None
    """The library's AI overrides as the search read them (``ModeChoice.library_ai``); ``None``:
    the pipeline reads them."""
    hypothesis: str | None = None
    """HyDE's cached hypothetical answer, when the search already read it (``ModeChoice``)."""
    agent_cache: AgentCacheLookup | None = None
    """The agentic answer cache's lookup for this search (``ModeChoice``); ``None``: nothing is
    looked up or stored."""


@dataclass(frozen=True, slots=True, kw_only=True)
class PipelineAnswer:
    """What a pipeline found, and how: the mode that really answered may be a cheaper one."""

    mode: RetrievalMode
    """The mode that answered: the one asked for, or a cheaper one."""
    hits: tuple[SearchHit, ...]
    """At most the asked limit, best first, all from the requested version."""
    candidates: int
    """Matching chunks looked at (a lower bound)."""
    reranked: int
    """Of those, how many a reranker reordered."""
    complete: bool
    """False when more matches exist than the limit allowed."""
    fallback_reason: FallbackReason | None = None
    """Why a cheaper mode answered, if one did."""
    cache_hit: bool = False
    """The agentic answer cache answered: no agent ran for this search."""
    weak_match: bool | None = None
    """The reranker's best score is under its threshold (``weak_match``); ``None`` when nothing
    reranked or its reranker has no measured threshold."""

    def cut(self, limit: int) -> PipelineAnswer:
        """Keep the best ``limit`` hits of an answer that holds more (the reranker's top N).

        Args:
            limit: How many hits the caller asked for.

        Returns:
            The answer with at most ``limit`` hits; not complete when hits were left out.
        """
        if len(self.hits) <= limit:
            return self
        return replace(self, hits=self.hits[:limit], complete=False)
