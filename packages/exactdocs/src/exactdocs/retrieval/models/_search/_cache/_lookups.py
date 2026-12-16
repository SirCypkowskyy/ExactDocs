"""What looking a question up in the agentic answer cache found (#100)."""

from dataclasses import dataclass

from exactdocs.retrieval.models._search._cache._entries import CachedAgentAnswer, CachedQuestion
from exactdocs.retrieval.models._search._cache._scopes import AgentCacheScope
from exactdocs.retrieval.models._search._spend import BudgetLimit


@dataclass(frozen=True, slots=True, kw_only=True)
class AgentCacheLookup:
    """What looking a question up in the agentic answer cache found, and what to store it under.

    A miss is stored under ``scope`` and ``question`` once the agent answers, so the question is
    embedded once per search.
    """

    scope: AgentCacheScope
    """The search's scope."""
    question: CachedQuestion
    """The search's question."""
    hit: CachedAgentAnswer | None = None
    """The most similar cached answer at or above the threshold whose picks the pinned version
    still holds; ``None``: the agent runs."""
    similarity: float = 0.0
    """How similar the hit's question is (0 without a hit)."""
    query: str = ""
    """The question's text, kept in memory for the search only (``store`` may embed it); never
    stored."""
    caller: str | None = None
    """The account searching: a question embedding at ``store`` counts to it."""
    own: tuple[BudgetLimit, ...] = ()
    """The library's own budgets, as the search read them."""
    embedded: bool = False
    """The lookup already tried to embed the question (``store`` does not try again)."""
