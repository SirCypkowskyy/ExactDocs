"""What an answer checks: the agent allowed, the tightest budgets, the quotes kept."""

from collections.abc import Sequence
from dataclasses import replace

from exactdocs.retrieval.constants._agents import MAX_QUOTE_CHARS
from exactdocs.retrieval.models import BudgetLimit, RetrievalMode, SpendWindow
from exactdocs.retrieval.use_cases._agentic import model_text


def may_use_agent(allowed: frozenset[RetrievalMode] | None) -> bool:
    """Say whether an account's mode rules let it run the agent.

    Args:
        allowed: The modes the account may use; ``None``: every mode.

    Returns:
        True without a limit, or when ``agentic`` is among the allowed modes.
    """
    return allowed is None or RetrievalMode.AGENTIC in allowed


def tightest(owns: Sequence[Sequence[BudgetLimit]]) -> tuple[BudgetLimit, ...]:
    """Merge several libraries' own budgets into the tightest of each window.

    An answer over several libraries counts to each of them (``AiCaller.also``); the harness
    checks one ``library`` ceiling for all of them, so it gets the tightest.

    Args:
        owns: Each library's own budgets.

    Returns:
        Per window, the lowest US dollar and token ceilings any of them sets.
    """
    merged: list[BudgetLimit] = []
    for window in SpendWindow:
        limits = [limit for own in owns for limit in own if limit.window is window]
        if not limits:
            continue
        usd = [limit.usd_micros for limit in limits if limit.usd_micros is not None]
        tokens = [limit.tokens for limit in limits if limit.tokens is not None]
        merged.append(
            replace(
                limits[0],
                usd_micros=min(usd) if usd else None,
                tokens=min(tokens) if tokens else None,
            )
        )
    return tuple(merged)


def quoted(quote: str | None, content: str) -> str | None:
    """Keep a quote only when the chunk holds it verbatim.

    Args:
        quote: What the model says it quoted.
        content: The chunk's text.

    Returns:
        The quote, made safe to show and cut at ``MAX_QUOTE_CHARS``; ``None`` when it is blank or
        not in the chunk.
    """
    if quote is None or not (wanted := quote.strip()) or wanted not in content:
        return None
    return model_text(wanted, MAX_QUOTE_CHARS)
