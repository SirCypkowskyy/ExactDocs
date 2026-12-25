"""How a library's AI overrides are written to its row and read back."""

from typing import Any

from sqlalchemy import Row

from exactdocs.retrieval.constants._spending import BUDGET_WINDOW_PREFIX
from exactdocs.retrieval.errors import InvalidModelRefError
from exactdocs.retrieval.kinds import SpendScope
from exactdocs.retrieval.models import (
    BudgetLimit,
    LibraryAi,
    ModelRef,
    RepoGuidance,
    RerankWith,
    SpendWindow,
)


def stored_guidance(text: str | None) -> RepoGuidance:
    """Read a library's repo guidance; a value this build does not know counts as off.

    Args:
        text: The stored ``RepoGuidance`` value.

    Returns:
        The setting.
    """
    return RepoGuidance(text) if text in RepoGuidance else RepoGuidance.OFF


def stored_budgets(row: Row[Any]) -> tuple[BudgetLimit, ...]:
    """Read a library's own budgets from its row.

    Args:
        row: The ``retrieval_library_settings`` row.

    Returns:
        One limit per window that has a ceiling.
    """
    found: list[BudgetLimit] = []
    for window in SpendWindow:
        usd = getattr(row, f"{BUDGET_WINDOW_PREFIX[window.value]}_usd_micros")
        tokens = getattr(row, f"{BUDGET_WINDOW_PREFIX[window.value]}_tokens")
        if usd is not None or tokens is not None:
            found.append(
                BudgetLimit(
                    scope_kind=SpendScope.LIBRARY, window=window, usd_micros=usd, tokens=tokens
                )
            )
    return tuple(found)


def budget_columns(ai: LibraryAi) -> dict[str, int | None]:
    """Write a library's own budgets as its row's columns.

    Args:
        ai: The library's overrides.

    Returns:
        The four budget columns.
    """
    columns: dict[str, int | None] = {}
    for window in SpendWindow:
        limit = ai.budget(window)
        columns[f"{BUDGET_WINDOW_PREFIX[window.value]}_usd_micros"] = (
            limit.usd_micros if limit else None
        )
        columns[f"{BUDGET_WINDOW_PREFIX[window.value]}_tokens"] = limit.tokens if limit else None
    return columns


def stored_rerank_with(text: str | None) -> RerankWith | None:
    """Read a stored reranker choice; one this build does not know counts as unset.

    Args:
        text: The stored value.

    Returns:
        The choice, or ``None``.
    """
    try:
        return None if text is None else RerankWith(text)
    except ValueError:
        return None


def stored_ref(text: str | None) -> ModelRef | None:
    """Read a stored ``<profile>:<model>``; one that no longer parses is dropped.

    Args:
        text: The stored text.

    Returns:
        The reference, or ``None``.
    """
    if text is None:
        return None
    try:
        return ModelRef.parse(text)
    except InvalidModelRefError:
        return None


def ref_text(ref: ModelRef | None) -> str | None:
    """Write a reference as stored.

    Args:
        ref: The reference.

    Returns:
        Its text, or ``None``.
    """
    return None if ref is None else str(ref)
