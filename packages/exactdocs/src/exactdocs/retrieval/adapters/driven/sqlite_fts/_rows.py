"""What one row of the FTS5 index holds of a chunk."""

import json
from collections.abc import Sequence
from typing import Any

from exactdocs.retrieval.models import (
    identifier_tokens,
)


def fts_row(rowid: int, heading_path: Sequence[str], content: str) -> dict[str, object]:
    """Return the values of one row of the FTS5 index, by `FTS_COLUMNS` name.

    libSQL's index holds the same rows; migrations freeze their own copy.

    Args:
        rowid: The chunk's row ID in ``retrieval_chunks``.
        heading_path: The chunk's heading path.
        content: The chunk's text.

    Returns:
        The row's column values, by name.
    """
    full = " / ".join(heading_path)
    heading = heading_path[-1] if heading_path else ""
    path = " / ".join(heading_path[:-1])
    return {
        "rowid": rowid,
        "heading": heading,
        "path": path,
        "text": content,
        "identifiers": identifier_tokens(f"{full}\n{content}"),
        "heading_words": identifier_tokens(heading),
        "path_words": identifier_tokens(path),
        "text_words": identifier_tokens(content),
    }


def fts_rows(chunks: Sequence[Any]) -> list[dict[str, object]]:
    """Turn ``retrieval_chunks`` rows into ``retrieval_search`` rows.

    Args:
        chunks: The chunk rows.

    Returns:
        The values of each index row.
    """
    return [fts_row(c.id, json.loads(c.heading_path), c.content) for c in chunks]
