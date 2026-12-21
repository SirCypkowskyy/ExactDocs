"""A library's own AI settings: models, reranker choice, budgets and repo guidance."""

from dataclasses import dataclass
from enum import StrEnum

from exactdocs.retrieval.constants._spending import (
    LIBRARY_BUDGET_NOT_LIBRARY,
    LIBRARY_BUDGET_TWICE,
    SPEND_SCOPE_LIBRARY,
)
from exactdocs.retrieval.errors import InvalidBudgetError
from exactdocs.retrieval.kinds import ModelRole
from exactdocs.retrieval.models._providers import ModelRef, ThinkingLevel
from exactdocs.retrieval.models._search._rerank import RerankWith
from exactdocs.retrieval.models._spend import BudgetLimit, SpendWindow


class RepoGuidance(StrEnum):
    """What a library's ``AGENTS.md`` / ``CLAUDE.md`` files do for agentic retrieval (RET-08).

    The files are repository content, so untrusted: they become system instructions only when
    the owner says the library is trusted.
    """

    OFF = "off"
    """Imports keep none and the agent gets none (the default)."""
    NOTES = "notes"
    """Each version keeps them; a folder's file reaches the agent as a user-channel note when it
    opens that folder (lists it, or reads an article in it)."""
    TRUSTED = "trusted"
    """As ``notes``, and the root's file is also part of the agent's system instructions."""


@dataclass(frozen=True, slots=True, kw_only=True)
class LibraryAi:
    """A library's AI overrides (RET-06). Never the embedding model: it is instance-wide."""

    enabled: bool = True
    """Off: nothing of the library is ever sent to a provider, and its searches are BM25."""
    llm: ModelRef | None = None
    """Its own LLM instead of the instance's."""
    judge: ModelRef | None = None
    """Its own judge instead of the instance's."""
    reranker: ModelRef | None = None
    """Its own reranker instead of the instance's."""
    llm_thinking: ThinkingLevel | None = None
    """Its own thinking level for the ``llm`` role (its own model or the instance's);
    ``None``: the instance's."""
    judge_thinking: ThinkingLevel | None = None
    """Its own thinking level for the ``judge`` role; ``None``: the instance's."""
    rerank_top_n: int | None = None
    """How many of its best candidates the reranker reorders; ``None``: the instance's."""
    rerank_with: RerankWith | None = None
    """What reranks its searches when both a cross-encoder and a judge are configured;
    ``None``: the instance's choice (``EXACTDOCS_AI__RERANK_WITH``)."""
    budgets: tuple[BudgetLimit, ...] = ()
    """Its own spend limits (scope kind ``library``, at most one per window), within the
    instance's: the tighter of the two applies."""
    repo_guidance: RepoGuidance = RepoGuidance.OFF
    """What its ``AGENTS.md`` / ``CLAUDE.md`` files do for agentic retrieval; off by default."""

    def __post_init__(self) -> None:
        """Refuse own budgets that limit another scope kind, or two for one window.

        Raises:
            InvalidBudgetError: A budget limits another scope kind, or a window has two.
        """
        if any(limit.scope_kind != SPEND_SCOPE_LIBRARY for limit in self.budgets):
            raise InvalidBudgetError(LIBRARY_BUDGET_NOT_LIBRARY)
        if len({limit.window for limit in self.budgets}) != len(self.budgets):
            raise InvalidBudgetError(LIBRARY_BUDGET_TWICE)

    def budget(self, window: SpendWindow) -> BudgetLimit | None:
        """Find the library's own budget for a window.

        Args:
            window: Day or month.

        Returns:
            The budget, or ``None`` when it has none.
        """
        return next((limit for limit in self.budgets if limit.window is window), None)

    def override(self, role: ModelRole) -> ModelRef | None:
        """Read the library's own model for ``role``.

        Args:
            role: The role.

        Returns:
            Its model; always ``None`` for the embedding role.
        """
        match role:
            case ModelRole.EMBEDDING:
                return None
            case ModelRole.RERANKER:
                return self.reranker
            case ModelRole.LLM:
                return self.llm
            case ModelRole.JUDGE:
                return self.judge

    def thinking(self, role: ModelRole) -> ThinkingLevel | None:
        """Read the library's own thinking level for ``role``.

        Args:
            role: The role.

        Returns:
            Its level; always ``None`` for a role that does not think.
        """
        match role:
            case ModelRole.LLM:
                return self.llm_thinking
            case ModelRole.JUDGE:
                return self.judge_thinking
            case _:
                return None

    @property
    def is_default(self) -> bool:
        """Say whether the library overrides nothing.

        Returns:
            True when AI is on and nothing is overridden.
        """
        return (
            self.enabled
            and not (self.llm or self.judge or self.reranker)
            and self.llm_thinking is None
            and self.judge_thinking is None
            and self.rerank_top_n is None
            and self.rerank_with is None
            and not self.budgets
            and self.repo_guidance is RepoGuidance.OFF
        )

    def profiles(self) -> frozenset[str]:
        """Name the profiles the overrides use.

        Returns:
            The profile names.
        """
        return frozenset(r.profile for r in (self.llm, self.judge, self.reranker) if r)
