"""Reads the spend limits from the settings."""

from exactdocs.bootstrap.settings import BudgetSettings
from exactdocs.retrieval.constants import MICROS_PER_USD
from exactdocs.retrieval.kinds import SpendScope
from exactdocs.retrieval.models import BudgetLimit, Budgets, SpendWindow


def budgets(settings: BudgetSettings) -> Budgets:
    """Turn the ``[ai.budgets]`` settings into retrieval's limits.

    Args:
        settings: The settings.

    Returns:
        One limit per scope kind and window that has a ceiling.
    """
    fields = {
        SpendScope.INSTANCE: "",
        SpendScope.LIBRARY: "per_library_",
        SpendScope.USER: "per_user_",
        SpendScope.EMBEDDING: "",
    }
    limits: list[BudgetLimit] = []
    for kind, prefix in fields.items():
        suffix = "_embedding" if kind == SpendScope.EMBEDDING else ""
        for window, name in ((SpendWindow.DAY, "daily"), (SpendWindow.MONTH, "monthly")):
            usd = getattr(settings, f"{prefix}{name}{suffix}_usd")
            tokens = getattr(settings, f"{prefix}{name}{suffix}_tokens")
            if usd is None and tokens is None:
                continue
            limits.append(
                BudgetLimit(
                    scope_kind=kind,
                    window=window,
                    usd_micros=None if usd is None else max(1, round(usd * MICROS_PER_USD)),
                    tokens=tokens,
                )
            )
    return Budgets(limits=tuple(limits), llm_searches_per_minute=settings.llm_searches_per_minute)
