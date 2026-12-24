"""The metadata filter of a query."""

from typing import Any

from exactdocs.retrieval.models import TagFilter, TagMatch

type Filter = dict[str, Any]


def tag_conditions(tag_filter: TagFilter) -> list[Filter]:
    """Translate a tag filter into Pinecone metadata conditions (on the ``tags`` list).

    Args:
        tag_filter: Which tags a chunk's article must carry.

    Returns:
        The conditions, all of which must hold; none for an empty filter.
    """
    if not tag_filter.tags:
        return []
    if tag_filter.match is TagMatch.ALL:
        return [{"tags": {"$in": [tag]}} for tag in tag_filter.tags]
    return [{"tags": {"$in": list(tag_filter.tags)}}]
