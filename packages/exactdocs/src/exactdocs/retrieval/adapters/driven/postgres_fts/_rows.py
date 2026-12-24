"""What one row of ``retrieval_search`` holds of a chunk."""

import json
from collections.abc import Sequence
from typing import Any

from exactdocs.retrieval.models import identifier_tokens


def search_row(chunk_id: int, heading_path: Sequence[str], content: str) -> dict[str, object]:
    """Return the values of one `retrieval_search` row (what FTS5's ``fts_row`` holds).

    Args:
        chunk_id: The chunk's `retrieval_chunks.id`.
        heading_path: The headings above the chunk, outermost first.
        content: The chunk's text.

    Returns:
        The row's columns, ``document`` excepted (PostgreSQL computes it).
    """
    full = " / ".join(heading_path)
    return {
        "chunk_id": chunk_id,
        "heading": heading_path[-1] if heading_path else "",
        "path": " / ".join(heading_path[:-1]),
        "body": content,
        "identifiers": identifier_tokens(f"{full}\n{content}"),
    }


def search_rows(chunks: Sequence[Any]) -> list[dict[str, object]]:
    """Return the rows of stored chunks (``id``, ``heading_path`` JSON, ``content``).

    Args:
        chunks: Rows of `retrieval_chunks`.

    Returns:
        Their `retrieval_search` rows.
    """
    return [search_row(c.id, json.loads(c.heading_path), c.content) for c in chunks]
