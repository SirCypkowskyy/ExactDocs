"""What a query asks for: the OData filter and the Lucene words, escaped."""

from collections.abc import Collection, Sequence

from exactdocs.retrieval.constants._search_servers import (
    AZURE_SEARCH_DELIMITERS,
    AZURE_SEARCH_LUCENE_SPECIAL,
)
from exactdocs.retrieval.models import TagFilter, TagMatch


def literal(value: str) -> str:
    """Quote a string for an OData filter.

    Args:
        value: The string.

    Returns:
        The literal (single quotes doubled inside).
    """
    return "'" + value.replace("'", "''") + "'"


def any_of(field_name: str, values: Collection[str]) -> str:
    """Return an OData clause matching any of these values (``search.in``, or ``eq`` clauses).

    Args:
        field_name: The field, or a lambda's variable.
        values: The values; at least one.

    Returns:
        The clause.
    """
    distinct = list(dict.fromkeys(values))
    for delimiter in AZURE_SEARCH_DELIMITERS:
        if not any(delimiter in v for v in distinct):
            joined = literal(delimiter.join(distinct))
            return f"search.in({field_name}, {joined}, {literal(delimiter)})"
    return "(" + " or ".join(f"{field_name} eq {literal(v)}" for v in distinct) + ")"


def version_filter(manifest_ids: Collection[str], tag_filter: TagFilter) -> str:
    """Return the OData filter of a query: these versions, and the tags.

    Args:
        manifest_ids: The versions; at least one.
        tag_filter: Which tags a chunk's article must carry.

    Returns:
        The filter.
    """
    clauses = [any_of("manifest_id", manifest_ids)]
    if tag_filter.tags and tag_filter.match is TagMatch.ALL:
        clauses += [f"tags/any(t: t eq {literal(tag)})" for tag in tag_filter.tags]
    elif tag_filter.tags:
        clauses.append(f"tags/any(t: {any_of('t', tag_filter.tags)})")
    return " and ".join(clauses)


def lucene_query(terms: Sequence[str]) -> str | None:
    """Return the full Lucene query matching any of the terms, each escaped: never syntax.

    Args:
        terms: The query's terms (``search_terms``: lower case, so ``AND`` is never an operator).

    Returns:
        The terms, escaped and separated by spaces; ``None`` when there are none.
    """
    escaped = [
        "".join(f"\\{c}" if c in AZURE_SEARCH_LUCENE_SPECIAL else c for c in term) for term in terms
    ]
    return " ".join(escaped) or None
