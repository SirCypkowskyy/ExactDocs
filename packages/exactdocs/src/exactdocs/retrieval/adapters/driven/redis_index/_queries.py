"""The query syntax: the versions and tags searched, and the words."""

from collections.abc import Collection

from exactdocs.retrieval.models import TagFilter, TagMatch


def _escape(value: str) -> str:
    """Escape a value for the query syntax: every ASCII character but letters, digits and ``_``.

    Letters of other scripts are left as they are (the Query Engine reads them as letters).

    Args:
        value: A term or a tag.

    Returns:
        The value, each such character preceded by a backslash.
    """
    return "".join(
        f"\\{ch}" if ch.isascii() and not ch.isalnum() and ch != "_" else ch for ch in value
    )


def any_of(name: str, values: Collection[str]) -> str:
    """Match a ``TAG`` field against any of these values.

    Args:
        name: The field.
        values: The values (at least one).

    Returns:
        ``@name:{a|b}``, each value escaped.
    """
    return f"@{name}:{{{'|'.join(_escape(v) for v in values)}}}"


def version_filter(manifest_ids: Collection[str], tag_filter: TagFilter) -> str:
    """Filter a query to these versions and the tag filter (applied before ranking).

    Args:
        manifest_ids: The versions searched (at least one).
        tag_filter: Which tags a chunk's article must carry.

    Returns:
        The query's filter clauses.
    """
    clauses = [any_of("manifest_id", dict.fromkeys(manifest_ids))]
    if tag_filter.tags and tag_filter.match is TagMatch.ALL:
        clauses += [any_of("tags", [t]) for t in tag_filter.tags]
    elif tag_filter.tags:
        clauses.append(any_of("tags", tag_filter.tags))
    return " ".join(clauses)


def any_word(terms: Collection[str]) -> str:
    """Match any of the terms in the ``TEXT`` fields (they are alternatives, never syntax).

    Args:
        terms: The query's terms (at least one).

    Returns:
        ``(@heading|path|text:(a|b))``, each term escaped.
    """
    return f"(@heading|path|text:({'|'.join(_escape(t) for t in dict.fromkeys(terms))}))"
