"""Entries as a table's rows, and the versions a table holds."""

from collections import Counter
from collections.abc import Sequence

import pyarrow as pa

from exactdocs.retrieval.adapters.driven.lancedb_index._database import LanceDBStore
from exactdocs.retrieval.adapters.driven.lancedb_index._queries import quoted
from exactdocs.retrieval.adapters.driven.lancedb_index._schema import table_schema
from exactdocs.retrieval.models import HeldVersion, IndexEntry, as_float32, identifier_tokens


def table_rows(entries: Sequence[IndexEntry], dimensions: int | None) -> pa.Table:
    """Turn entries into a table's rows.

    Args:
        entries: The entries (with their vectors, for a space).
        dimensions: The space's dimensions; ``None`` for the search table.

    Returns:
        The rows.
    """
    rows = []
    for entry in entries:
        *above, heading = entry.heading_path or ("",)
        row: dict[str, object] = {
            "manifest_id": entry.manifest_id,
            "library": entry.library,
            "version_id": entry.version_id,
            "chunk_id": entry.chunk_id,
            "article_path": entry.article_path,
            "tags": list(entry.tags),
            "heading_words": identifier_tokens(heading),
            "path_words": identifier_tokens(" ".join(above)),
            "body_words": identifier_tokens(entry.content),
        }
        if dimensions is not None:
            row["vector"] = list(as_float32(entry.vector or ()))
        rows.append(row)
    return pa.Table.from_pylist(rows, schema=table_schema(dimensions))


def held_versions(rows: pa.Table) -> list[HeldVersion]:
    """Count the rows of each version.

    Args:
        rows: The ``manifest_id`` and ``library`` columns of some rows.

    Returns:
        One per version, by manifest ID.
    """
    counts = Counter(
        zip(rows.column("manifest_id").to_pylist(), rows.column("library").to_pylist(), strict=True)
    )
    return [
        HeldVersion(manifest_id=manifest_id, library=library, entries=entries)
        for (manifest_id, library), entries in sorted(counts.items())
    ]


async def held_in(store: LanceDBStore, name: str, library: str | None) -> list[HeldVersion]:
    """List the versions a table holds rows of.

    Args:
        store: The database.
        name: The table.
        library: Only this library's, if given.

    Returns:
        One per version held; empty for a table not made yet.
    """
    table = await store.table(name)
    if table is None:
        return []
    query = table.query().select(["manifest_id", "library"])
    if library is not None:
        query = query.where(f"library = {quoted(library)}")
    return held_versions(await query.to_arrow())
