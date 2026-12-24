"""A chunk's row in Milvus: its key, its words and its fields."""

import hashlib
from collections.abc import Sequence
from typing import Any

from exactdocs.retrieval.constants._vector_databases import (
    MILVUS_TEXT_FIELD,
    MILVUS_TEXT_LENGTH,
    MILVUS_VECTOR_FIELD,
)
from exactdocs.retrieval.models import IndexEntry, identifier_tokens


def row_key(manifest_id: str, chunk_id: str) -> str:
    """Return the primary key of a chunk's row in a version: the same every time it is written.

    Args:
        manifest_id: The version's manifest.
        chunk_id: The chunk.

    Returns:
        64 hex digits (SHA-256), so writing the entry again replaces its row.
    """
    return hashlib.sha256(f"{manifest_id}\n{chunk_id}".encode()).hexdigest()


def bm25_text(entry: IndexEntry) -> str:
    """Return the words BM25 ranks an entry by: its headings and text, cut to fit the field.

    Args:
        entry: The entry.

    Returns:
        ``identifier_tokens`` of the heading path and the content, at most
        ``MILVUS_TEXT_LENGTH`` bytes, cut at a word.
    """
    text = identifier_tokens(" ".join((*entry.heading_path, entry.content)))
    encoded = text.encode()
    if len(encoded) <= MILVUS_TEXT_LENGTH:
        return text
    cut = encoded[:MILVUS_TEXT_LENGTH].decode(errors="ignore")
    return cut.rsplit(" ", 1)[0]


def table_row(entry: IndexEntry, vector: Sequence[float], *, hybrid: bool) -> dict[str, Any]:
    """Return an entry's row.

    Args:
        entry: The entry.
        vector: Its vector.
        hybrid: The collection keeps the words for BM25.

    Returns:
        The row, by field.
    """
    row: dict[str, Any] = {
        "pk": row_key(entry.manifest_id, entry.chunk_id),
        "manifest_id": entry.manifest_id,
        "library": entry.library,
        "version_id": entry.version_id,
        "chunk_id": str(entry.chunk_id),
        "article_path": entry.article_path,
        "tags": list(entry.tags),
        MILVUS_VECTOR_FIELD: list(vector),
    }
    if hybrid:
        row[MILVUS_TEXT_FIELD] = bm25_text(entry)
    return row
