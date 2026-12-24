"""What Redis stores for a chunk: the fields of its hash, and the index over them."""

import struct
from collections.abc import Sequence

from exactdocs.retrieval.constants._indexes import HEADING_WEIGHT, PATH_WEIGHT, TEXT_WEIGHT
from exactdocs.retrieval.constants._search_servers import (
    REDIS_SORTABLE,
    REDIS_TAG_FIELDS,
    REDIS_TAG_SEPARATOR,
)
from exactdocs.retrieval.models import IndexEntry, VectorMetric, identifier_tokens


def _indexed_text(text: str) -> str:
    """Make a ``TEXT`` field's value: the identifier tokens, ``-`` and ``.`` kept in a token.

    The Query Engine splits words on punctuation unless it is escaped, and the tokens of
    ``identifier_tokens`` keep ``-`` and ``.`` inside (``--dry-run``, ``v1.2``).

    Args:
        text: Headings or a chunk's text.

    Returns:
        The tokens, separated by spaces, ``-`` and ``.`` escaped.
    """
    return identifier_tokens(text).replace("-", "\\-").replace(".", "\\.")


def text_fields(entry: IndexEntry) -> dict[str, str | bytes]:
    """Return an entry's three ``TEXT`` fields: its heading, the headings above, its text.

    Args:
        entry: The entry.

    Returns:
        The fields, by name.
    """
    heading = entry.heading_path[-1] if entry.heading_path else ""
    return {
        "heading": _indexed_text(heading),
        "path": _indexed_text(" / ".join(entry.heading_path[:-1])),
        "text": _indexed_text(entry.content),
    }


def tag_fields(entry: IndexEntry) -> dict[str, str | bytes]:
    """Return an entry's ``TAG`` fields (``tags`` left out when it has none), and its path.

    Args:
        entry: The entry.

    Returns:
        The fields, by name.
    """
    fields: dict[str, str | bytes] = {
        "manifest_id": entry.manifest_id,
        "library": entry.library,
        "version_id": entry.version_id,
        "chunk_id": entry.chunk_id,
        "article_path": entry.article_path,
    }
    if entry.tags:
        fields["tags"] = REDIS_TAG_SEPARATOR.join(entry.tags)
    return fields


def vector_bytes(vector: Sequence[float]) -> bytes:
    """Pack a vector as the ``FLOAT32`` field holds it (little-endian).

    Args:
        vector: The values.

    Returns:
        Four bytes per value.
    """
    return struct.pack(f"<{len(vector)}f", *vector)


def distance_metric(metric: VectorMetric) -> str:
    """Map a space's metric to the Query Engine's ``DISTANCE_METRIC``.

    Args:
        metric: The space's metric.

    Returns:
        Its name in ``FT.CREATE``.
    """
    match metric:
        case VectorMetric.COSINE:
            return "COSINE"


def index_schema(*, text: bool) -> list[object]:
    """Return the ``SCHEMA`` arguments both kinds of index share.

    Args:
        text: Include the three weighted ``TEXT`` fields.

    Returns:
        The arguments.
    """
    schema: list[object] = []
    for name in REDIS_TAG_FIELDS:
        schema += [name, "TAG", "CASESENSITIVE", *(["SORTABLE"] if name in REDIS_SORTABLE else [])]
    schema += ["tags", "TAG", "SEPARATOR", REDIS_TAG_SEPARATOR, "CASESENSITIVE"]
    if text:
        weights = (("heading", HEADING_WEIGHT), ("path", PATH_WEIGHT), ("text", TEXT_WEIGHT))
        for name, weight in weights:
            schema += [name, "TEXT", "WEIGHT", weight, "NOSTEM"]
    return schema


def accept_index(info: object) -> None:
    """Accept an existing search index as it is.

    Args:
        info: ``FT.INFO``'s reply.
    """
    del info
