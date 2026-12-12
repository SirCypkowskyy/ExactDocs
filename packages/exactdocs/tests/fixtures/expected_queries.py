"""The rule of ``docs-repo/expected-queries.yaml`` that the ranking suite and behave share."""

from collections.abc import Mapping, Sequence
from typing import Any


def leads(entry: Mapping[str, Any], wanted: object, ranked: Sequence[object]) -> bool:
    """Whether ``wanted`` ranks first, or within the entry's ``top_n`` when it has one.

    Args:
        entry: The table's entry.
        wanted: The expected hit; ``None``: no hit at all.
        ranked: The hits, best first.

    Returns:
        Whether the entry holds.
    """
    return wanted in (list(ranked[: entry.get("top_n", 1)]) or [None])
