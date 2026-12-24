"""What a search asks of Milvus: the filter, with every value quoted, and the distance."""

import json
from collections.abc import Collection, Iterable

from exactdocs.retrieval.models import TagFilter, TagMatch


def literal(value: str) -> str:
    """Quote a string for a Milvus filter expression (Milvus Lite takes no expression templates).

    Args:
        value: The string.

    Returns:
        A double-quoted literal with backslash escapes, which Milvus and Milvus Lite both read.
    """
    return json.dumps(value, ensure_ascii=False)


def listed(values: Iterable[str]) -> str:
    """Quote strings as a filter expression's list.

    Args:
        values: The strings.

    Returns:
        ``["a", "b"]``.
    """
    return f"[{', '.join(literal(v) for v in values)}]"


def search_filter(manifest_ids: Collection[str], tag_filter: TagFilter) -> str:
    """Return the filter of a search: these versions, and the tags if the filter names any.

    Args:
        manifest_ids: The versions searched.
        tag_filter: Which tags a chunk's article must carry.

    Returns:
        The filter expression.
    """
    where = f"manifest_id in {listed(dict.fromkeys(manifest_ids))}"
    if not tag_filter.tags:
        return where
    contains = "ARRAY_CONTAINS_ALL" if tag_filter.match is TagMatch.ALL else "ARRAY_CONTAINS_ANY"
    return f"{where} and {contains}(tags, {listed(tag_filter.tags)})"


def cosine_distance(similarity: float) -> float:
    """Turn Milvus' cosine similarity into the cosine distance the port speaks.

    Args:
        similarity: What Milvus calls the hit's distance with ``COSINE``: higher is nearer.

    Returns:
        ``1 - similarity``, within 0 to 2.
    """
    return min(2.0, max(0.0, 1.0 - similarity))
