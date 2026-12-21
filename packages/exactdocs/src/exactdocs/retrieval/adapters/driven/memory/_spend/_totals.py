"""Sums of spend rows."""

from collections.abc import Mapping

from exactdocs.retrieval.models import SpendEntry, SpendKey


def summed_rows(
    first: Mapping[SpendKey, SpendEntry], second: Mapping[SpendKey, SpendEntry]
) -> dict[SpendKey, SpendEntry]:
    """Add two sets of rows key by key.

    Args:
        first: Some rows.
        second: Others.

    Returns:
        Every key of either, its counters summed.
    """
    summed = dict(first)
    for key, row in second.items():
        summed[key] = summed[key].plus(row) if key in summed else row
    return summed
