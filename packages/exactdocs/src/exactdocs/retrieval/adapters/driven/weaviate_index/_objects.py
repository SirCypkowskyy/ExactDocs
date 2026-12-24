"""A chunk's object in Weaviate, and the hits some objects make."""

import uuid
from collections.abc import Collection, Sequence
from typing import Any

from exactdocs.retrieval.constants._search_servers import (
    WEAVIATE_HELD_SEPARATOR,
    WEAVIATE_OBJECT_NAMESPACE,
)
from exactdocs.retrieval.models import BackendHit, ChunkId, IndexEntry, identifier_tokens


def object_id(manifest_id: str, chunk_id: str) -> uuid.UUID:
    """Return the UUID of a chunk's object in a version: the same every time it is written.

    Args:
        manifest_id: The version's manifest.
        chunk_id: The chunk.

    Returns:
        A UUID (v5), so writing the entry again replaces its object.
    """
    return uuid.uuid5(WEAVIATE_OBJECT_NAMESPACE, f"{manifest_id}\n{chunk_id}")


def properties_of(entry: IndexEntry) -> dict[str, Any]:
    """Return an entry's object properties: what filters, counts and BM25 read.

    Args:
        entry: The entry.

    Returns:
        The properties, by name.
    """
    heading = entry.heading_path[-1] if entry.heading_path else ""
    return {
        "manifest_id": entry.manifest_id,
        "library": entry.library,
        "version_id": entry.version_id,
        "chunk_id": str(entry.chunk_id),
        "article_path": entry.article_path,
        "tags": list(entry.tags),
        "held_key": f"{entry.library}{WEAVIATE_HELD_SEPARATOR}{entry.manifest_id}",
        "heading": identifier_tokens(heading),
        "path": identifier_tokens(" / ".join(entry.heading_path[:-1])),
        "body": identifier_tokens(entry.content),
    }


def ranked_hits(found: Sequence[Any], wanted: Collection[str], limit: int) -> list[BackendHit]:
    """Turn a scored query's objects into hits: best first, ties by chunk ID, cut at ``limit``.

    Args:
        found: The objects Weaviate returned (with their score).
        wanted: The versions searched (a hit of any other is dropped, should one slip in).
        limit: The most hits.

    Returns:
        The hits.
    """
    hits = [
        BackendHit(
            manifest_id=str(o.properties["manifest_id"]),
            chunk_id=ChunkId(str(o.properties["chunk_id"])),
            score=float(o.metadata.score or 0.0),
        )
        for o in found
        if o.properties.get("manifest_id") in wanted
    ]
    hits.sort(key=lambda h: (-h.score, h.chunk_id, h.manifest_id))
    return hits[:limit]
