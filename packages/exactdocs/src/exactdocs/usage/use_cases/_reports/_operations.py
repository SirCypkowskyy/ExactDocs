"""Counts per operation, added up per group."""

from collections import defaultdict
from collections.abc import Callable, Iterable

from exactdocs.usage.models import (
    Operation,
    UsageSum,
)

type _Counts = defaultdict[Operation, int]


def empty_counts() -> _Counts:
    """Return an empty count per operation.

    Returns:
        Zero for every operation.
    """
    return defaultdict(int)


def grouped[K](sums: Iterable[UsageSum], key: Callable[[UsageSum], K]) -> dict[K, _Counts]:
    """Add up sums per group and operation.

    Args:
        sums: The sums, each with its operation.
        key: The group a sum belongs to.

    Returns:
        Each group's counts per operation.
    """
    groups: dict[K, _Counts] = {}
    for found in sums:
        if found.operation is not None:
            groups.setdefault(key(found), empty_counts())[found.operation] += found.count
    return groups
