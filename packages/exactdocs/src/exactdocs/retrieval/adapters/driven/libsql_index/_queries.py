"""Parts of the SQL that depend on the call: the tag condition and the placeholders."""

import json

from exactdocs.retrieval.constants._embedded import LIBSQL_TAG_CONDITIONS
from exactdocs.retrieval.models import TagFilter


def tag_condition(tag_filter: TagFilter) -> tuple[str, list[object]]:
    """Return the SQL condition of a tag filter on an entry ``e``, and its argument.

    Args:
        tag_filter: The filter.

    Returns:
        The condition (empty without tags) and its arguments.
    """
    if not tag_filter.tags:
        return "", []
    return LIBSQL_TAG_CONDITIONS[tag_filter.match.value], [json.dumps(list(tag_filter.tags))]


def placeholders(count: int) -> str:
    """Return ``count`` comma-separated placeholders.

    Args:
        count: How many.

    Returns:
        ``?, ?, ...``.
    """
    return ", ".join("?" * count)
