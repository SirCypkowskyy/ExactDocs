"""The retrieval modes an account may use."""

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
