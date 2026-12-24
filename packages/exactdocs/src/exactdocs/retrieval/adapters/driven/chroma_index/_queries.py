"""The metadata filters a search applies before ranking."""

from collections.abc import Collection, Sequence
from typing import Any

from exactdocs.retrieval.adapters.driven.chroma_index._rows import tag_key
from exactdocs.retrieval.models import (
    TagFilter,
    TagMatch,
)

type Where = dict[str, Any]
"""A Chroma metadata filter."""


def _every(clauses: Sequence[Where]) -> Where:
    """Join filter clauses with ``$and`` (Chroma wants two or more there).

    Args:
        clauses: One or more clauses.

    Returns:
        The clause, or their conjunction.
    """
    return clauses[0] if len(clauses) == 1 else {"$and": list(clauses)}


def search_filter(manifest_ids: Collection[str], tag_filter: TagFilter) -> Where:
    """Filter a search to these versions and the tag filter (applied before ranking).

    Args:
        manifest_ids: The versions searched.
        tag_filter: Which tags a chunk's article must carry.

    Returns:
        The Chroma ``where`` filter.
    """
    clauses: list[Where] = [{"manifest_id": {"$in": sorted(set(manifest_ids))}}]
    tags: list[Where] = [{tag_key(t): True} for t in dict.fromkeys(tag_filter.tags)]
    if tags and tag_filter.match is TagMatch.ALL:
        clauses += tags
    elif tags:
        clauses.append(tags[0] if len(tags) == 1 else {"$or": tags})
    return _every(clauses)
