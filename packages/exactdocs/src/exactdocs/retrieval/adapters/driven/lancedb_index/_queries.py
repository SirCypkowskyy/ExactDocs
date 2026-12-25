"""The full-text query and the filters, with every value quoted."""

from collections.abc import Collection, Iterator

from lancedb.query import MultiMatchQuery

from exactdocs.retrieval.constants._embedded import LANCEDB_IN_BATCH, LANCEDB_WORD_COLUMNS
from exactdocs.retrieval.constants._indexes import HEADING_WEIGHT, PATH_WEIGHT, TEXT_WEIGHT
from exactdocs.retrieval.models import TagFilter, TagMatch, TextQuery


def words_match(query: TextQuery) -> MultiMatchQuery:
    """Match any of the query's terms in the three word columns, the heading weighing most.

    The terms are matched as words, never parsed: LanceDB splits them on spaces only.

    Args:
        query: The query; its terms hold no spaces.

    Returns:
        The full-text query.
    """
    return MultiMatchQuery(
        " ".join(query.terms),
        list(LANCEDB_WORD_COLUMNS),
        boosts=[HEADING_WEIGHT, PATH_WEIGHT, TEXT_WEIGHT],
    )


def quoted(value: str) -> str:
    """Quote a value as an SQL string literal.

    Args:
        value: The value.

    Returns:
        The literal.
    """
    return "'" + value.replace("'", "''") + "'"


def listed(values: Collection[str]) -> str:
    """Quote values as an SQL list.

    Args:
        values: The values.

    Returns:
        ``'a', 'b'``.
    """
    return ", ".join(quoted(v) for v in dict.fromkeys(values))


def search_filter(manifest_ids: Collection[str], tag_filter: TagFilter) -> str:
    """Filter a search to the versions and the tags (LanceDB applies it before ranking).

    Args:
        manifest_ids: The versions searched; not empty.
        tag_filter: Which tags a chunk's article must carry.

    Returns:
        The predicate.
    """
    where = f"manifest_id IN ({listed(manifest_ids)})"
    if tag_filter.tags:
        has = "array_has_all" if tag_filter.match is TagMatch.ALL else "array_has_any"
        where += f" AND {has}(tags, [{listed(tag_filter.tags)}])"
    return where


def batches(values: Collection[str]) -> Iterator[list[str]]:
    """Cut values into lists short enough for one ``IN (...)``.

    Args:
        values: The values.

    Yields:
        At most ``LANCEDB_IN_BATCH`` values at a time.
    """
    distinct = list(dict.fromkeys(values))
    for start in range(0, len(distinct), LANCEDB_IN_BATCH):
        yield distinct[start : start + LANCEDB_IN_BATCH]
