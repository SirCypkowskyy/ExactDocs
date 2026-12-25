"""What a search asks for, and the hits made of its rows."""

from collections.abc import Collection, Sequence

from exactdocs.retrieval.adapters.driven.mongodb_index._documents import Document
from exactdocs.retrieval.constants._indexes import HEADING_WEIGHT, PATH_WEIGHT, TEXT_WEIGHT
from exactdocs.retrieval.constants._search_servers import MONGODB_TEXT_FIELDS
from exactdocs.retrieval.models import BackendHit, ChunkId, TagFilter, TagMatch


def _search_filter(manifest_ids: Collection[str], tag_filter: TagFilter) -> list[Document]:
    """Return the ``$search`` filter clauses: these versions, and the tags.

    Args:
        manifest_ids: The versions.
        tag_filter: Which tags a chunk's article must carry.

    Returns:
        The clauses, for a ``compound`` operator's ``filter``.
    """
    clauses: list[Document] = [{"in": {"path": "manifest_id", "value": list(manifest_ids)}}]
    if tag_filter.tags and tag_filter.match is TagMatch.ALL:
        clauses += [{"equals": {"path": "tags", "value": tag}} for tag in tag_filter.tags]
    elif tag_filter.tags:
        clauses.append({"in": {"path": "tags", "value": list(tag_filter.tags)}})
    return clauses


def any_word(
    manifest_ids: Collection[str], terms: Sequence[str], tag_filter: TagFilter
) -> Document:
    """Return the ``compound`` operator matching any term, in these versions only.

    Each term is analysed as the fields were (whitespace only): it is never parsed as syntax.

    Args:
        manifest_ids: The versions.
        terms: The query's terms (alternatives).
        tag_filter: Which tags a chunk's article must carry.

    Returns:
        The operator.
    """
    should = [
        {"text": {"query": list(terms), "path": name, "score": {"boost": {"value": weight}}}}
        for name, weight in zip(
            MONGODB_TEXT_FIELDS, (HEADING_WEIGHT, PATH_WEIGHT, TEXT_WEIGHT), strict=True
        )
    ]
    return {
        "compound": {
            "filter": _search_filter(manifest_ids, tag_filter),
            "should": should,
            "minimumShouldMatch": 1,
        }
    }


def vector_filter(manifest_ids: Collection[str], tag_filter: TagFilter) -> Document:
    """Return the ``$vectorSearch`` pre-filter: these versions, and the tags.

    Args:
        manifest_ids: The versions.
        tag_filter: Which chunks may be returned.

    Returns:
        The filter (MQL).
    """
    clauses: list[Document] = [{"manifest_id": {"$in": list(manifest_ids)}}]
    if tag_filter.tags and tag_filter.match is TagMatch.ALL:
        clauses += [{"tags": {"$eq": tag}} for tag in tag_filter.tags]
    elif tag_filter.tags:
        clauses.append({"tags": {"$in": list(tag_filter.tags)}})
    return clauses[0] if len(clauses) == 1 else {"$and": clauses}


def row_hit(row: Document, score: str = "score") -> BackendHit:
    """Make a hit of an aggregation's row.

    Args:
        row: The row: ``manifest_id``, ``chunk_id`` and a score.
        score: The score's field.

    Returns:
        The hit.
    """
    return BackendHit(
        manifest_id=str(row["manifest_id"]),
        chunk_id=ChunkId(str(row["chunk_id"])),
        score=float(row[score]),
    )


def ranked_hits(hits: Sequence[BackendHit], limit: int) -> list[BackendHit]:
    """Order hits best first, ties by chunk ID then manifest ID, and cut at the limit.

    Args:
        hits: The hits.
        limit: The most hits.

    Returns:
        The hits.
    """
    return sorted(hits, key=lambda h: (-h.score, h.chunk_id, h.manifest_id))[:limit]
