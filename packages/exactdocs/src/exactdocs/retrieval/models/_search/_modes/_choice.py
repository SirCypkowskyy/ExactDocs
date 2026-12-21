"""The mode a search runs in, whether it reranks, and why a better mode was skipped."""

from collections.abc import Mapping
from dataclasses import dataclass, field, replace

from exactdocs.retrieval.kinds import ModelRole
from exactdocs.retrieval.models._providers import ModelRef, ProviderProfile
from exactdocs.retrieval.models._search._cache import AgentCacheLookup
from exactdocs.retrieval.models._search._modes._fallback import FallbackReason
from exactdocs.retrieval.models._search._modes._kinds import ModeSource, RetrievalMode
from exactdocs.retrieval.models._search._overrides import LibraryAi
from exactdocs.retrieval.models._search._rerank import RerankWith


@dataclass(frozen=True, slots=True, kw_only=True)
class ModeChoice:
    """The mode a search runs in, whether it reranks, and why a better mode was skipped."""

    mode: RetrievalMode
    """The mode whose pipeline runs."""
    rerank: bool
    """A reranker is configured: the best candidates are reordered after the pipeline."""
    fallback_reason: FallbackReason | None = None
    """Why the library's or the instance's mode was skipped, if it was."""
    source: ModeSource = ModeSource.DEFAULT
    """Who chose the mode the search set out to run: ``wanted`` when a setting was skipped, else
    ``mode``."""
    wanted: RetrievalMode | None = None
    """The mode a setting named, or the one a limit skipped, when ``mode`` is a cheaper one;
    ``None``: ``mode`` is the mode that was wanted."""
    models: Mapping[ModelRole, str] = field(default_factory=dict)
    """The model of each role configured for the library, as its provider spells it, read with
    the roles by ``RetrievalModes.choose``: a result names the models of the steps that ran."""
    reranker: RerankWith | None = None
    """What reorders them (``rerank``): the cross-encoder or the judge; set by
    ``RetrievalModes.choose`` from the library's choice, ``None`` without reranking."""
    rerank_top_n: int = 0
    """How many of the best candidates the reranker reorders (the library's, else the
    instance's); 0 when there is no reranking."""
    library_ai: LibraryAi | None = None
    """The library's AI overrides as read for this search, so the reranker and the library's own
    budgets resolve from the same read; ``None`` when the choice was not made for a library."""
    caller: str | None = None
    """The account the search counts to (set with the budgets, ``within_budget``); ``None`` for a
    stdio MCP process."""
    cheaper: RetrievalMode = RetrievalMode.BM25
    """The best mode without an LLM step: what answers when a budget or the rate limit skips
    the LLM step of ``mode``."""
    hypothesis: str | None = None
    """HyDE's cached hypothetical answer, read once by ``within_budget``: the pipeline uses it
    instead of reading the cache again or calling the LLM."""
    agent_cache: AgentCacheLookup | None = None
    """What an agentic search found in the agentic answer cache, looked up once by
    ``within_budget``: a hit answers without the agent; a miss is stored under it."""
    reranker_profile: tuple[ModelRef, ProviderProfile] | None = None
    """The cross-encoder's model and profile, read once per search (by ``within_budget`` when a
    budget needs its kind, else by the rerank stage): its kind, its timeout, the reranker built and
    its spend all come from this read. ``None``: not read yet."""

    def depth(self, limit: int) -> int:
        """Say how many hits the pipeline is asked for.

        Args:
            limit: How many hits the caller shows at most.

        Returns:
            The reranker's top N when the search reranks and that is more, else ``limit``.
        """
        return max(limit, self.rerank_top_n) if self.rerank else limit

    def without_llm(self, reason: FallbackReason) -> ModeChoice:
        """Fall back to the cheaper mode, saying why.

        Args:
            reason: ``llm_budget_reached`` or ``llm_rate_limited``.

        Returns:
            The cheaper choice, reranking as before.
        """
        return replace(
            self, mode=self.cheaper, fallback_reason=reason, wanted=self.wanted or self.mode
        )
