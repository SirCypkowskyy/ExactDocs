"""What a caller may use, and how its cached answers are kept apart."""

import hashlib
import hmac
from collections.abc import Iterable

from exactdocs.retrieval.models import ModeRule, RetrievalMode, Searcher


def allowed_modes(
    rules: Iterable[ModeRule], searcher: Searcher | None
) -> frozenset[RetrievalMode] | None:
    """Work out the modes an account may use: what its role's and its groups' rules allow, together.

    Rules only add to each other (there is no deny), and ``bm25`` is always allowed, so a search
    can always be answered.

    Args:
        rules: The mode rules in force.
        searcher: The account searching; ``None`` for work no person started.

    Returns:
        The allowed modes; ``None`` (every mode) when no rule matches the account.
    """
    if searcher is None:
        return None
    matching = [rule.modes for rule in rules if rule.matches(searcher)]
    if not matching:
        return None
    return frozenset({RetrievalMode.BM25}).union(*matching)


def caller_audience(caller: str | None, *, key: bytes) -> str:
    """Name the caller whose answers a ``scope = "caller"`` cache keeps apart.

    Args:
        caller: The account searching; ``None`` for a stdio MCP process.
        key: The instance's agentic cache key.

    Returns:
        An HMAC-SHA256 (hex) of the account, never its name.
    """
    return hmac.new(key, f"caller:{caller or ''}".encode(), hashlib.sha256).hexdigest()
