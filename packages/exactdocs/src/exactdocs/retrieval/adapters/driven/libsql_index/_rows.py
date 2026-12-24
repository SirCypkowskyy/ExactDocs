"""What a row holds of an entry, and the versions some rows count."""

import struct
from collections.abc import Sequence

from exactdocs.retrieval.adapters.driven.libsql_index._engines import Row
from exactdocs.retrieval.adapters.driven.sqlite_fts import fts_row
from exactdocs.retrieval.constants import FTS_COLUMNS
from exactdocs.retrieval.models import HeldVersion


def held_versions(rows: Sequence[Row]) -> list[HeldVersion]:
    """Turn ``(manifest_id, library, count)`` rows into held versions.

    Args:
        rows: The rows, by manifest ID.

    Returns:
        One per version held.
    """
    return [HeldVersion(manifest_id=m, library=lib, entries=int(n)) for m, lib, n in rows]


def packed(vector: Sequence[float]) -> bytes:
    """Pack a vector as libSQL's ``F32_BLOB`` holds it (little-endian float32).

    Args:
        vector: The values.

    Returns:
        The bytes.
    """
    return struct.pack(f"<{len(vector)}f", *vector)


def fts_values(heading_path: Sequence[str], content: str) -> list[object]:
    """Return one FTS5 row's values in ``FTS_COLUMNS`` order, as SQLite's index holds them.

    Args:
        heading_path: The chunk's heading path.
        content: The chunk's text.

    Returns:
        The values.
    """
    row = fts_row(0, heading_path, content)
    return [row[name] for name, _ in FTS_COLUMNS]
