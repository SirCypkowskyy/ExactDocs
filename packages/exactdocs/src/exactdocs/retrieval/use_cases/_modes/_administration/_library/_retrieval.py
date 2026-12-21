"""Describe a library's retrieval setting and the mode its searches run in now."""

from dataclasses import replace

from exactdocs.retrieval.dtos import LibraryBudgets, LibraryRetrievalOut, ModeStatusOut
from exactdocs.retrieval.kinds import ModelRole
from exactdocs.retrieval.models import (
    Budgets,
    LibraryAi,
    ModelRef,
    RetrievalMode,
    SpendWindow,
)
from exactdocs.retrieval.use_cases._modes._retrieval import RetrievalModes


async def library_retrieval(
    modes: RetrievalModes, library: str, mode: RetrievalMode | None, ai: LibraryAi
) -> LibraryRetrievalOut:
    """Describe a library's setting and what a search without ``mode`` would run in now.

    Args:
        modes: The instance's modes.
        library: The library's ID as the catalog spells it.
        mode: The library's setting.
        ai: The library's AI overrides.

    Returns:
        The setting, the effective mode and the modes on offer.
    """
    registry = await modes.registry(library, ai)
    choice = registry.choose(asked=None, library=mode, instance=modes.instance_mode)
    budgets = modes.spend.budgets if modes.spend is not None else Budgets()
    return LibraryRetrievalOut(
        library=library,
        mode=mode,
        instance_mode=modes.instance_mode,
        effective_mode=choice.mode,
        fallback_reason=choice.fallback_reason,
        available_modes=list(registry.available()),
        modes=ModeStatusOut.all_of(replace(registry, allowed=await modes.policy.allowed())),
        configured_roles=[r for r in ModelRole if r in registry.roles],
        ai_enabled=ai.enabled,
        llm=_ref_text(ai.llm),
        judge=_ref_text(ai.judge),
        reranker=_ref_text(ai.reranker),
        llm_thinking=ai.llm_thinking,
        judge_thinking=ai.judge_thinking,
        rerank_top_n=ai.rerank_top_n,
        effective_rerank_top_n=modes.rerank_top_n(ai),
        rerank_with=ai.rerank_with,
        instance_rerank_with=modes.rerank_with,
        effective_reranker=modes.reranker_of(registry.roles, ai),
        budgets=LibraryBudgets.from_limits(ai.budgets),
        budget_ceilings=LibraryBudgets.from_ceilings(
            budgets.ceiling(SpendWindow.DAY), budgets.ceiling(SpendWindow.MONTH)
        ),
        repo_guidance=ai.repo_guidance,
    )


def _ref_text(ref: ModelRef | None) -> str | None:
    """Write a model reference back as text.

    Args:
        ref: The reference.

    Returns:
        ``<profile>:<model>``, or ``None``.
    """
    return None if ref is None else str(ref)
