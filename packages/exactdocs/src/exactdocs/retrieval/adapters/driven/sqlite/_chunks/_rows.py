"""The rows of a chunk and of a manifest, written and read back."""

import json
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import Row

from exactdocs.retrieval.models import (
    Chunk,
    ChunkHeading,
    ChunkId,
    IndexedManifest,
    ManifestChunk,
    StoredChunk,
)


def iso(moment: datetime) -> str:
    """UTC ISO 8601, so stored timestamps compare as text.

    Args:
        moment: A timezone-aware time.

    Returns:
        The time in UTC, ISO 8601.
    """
    return moment.astimezone(UTC).isoformat()


def stored_chunk(manifest_id: str, row: Row[Any]) -> StoredChunk:
    """Map a row of ``stored_chunks`` to a stored chunk.

    Args:
        manifest_id: The manifest the row was read for.
        row: The row.

    Returns:
        The chunk with its manifest row.
    """
    return StoredChunk(
        manifest_id=manifest_id,
        version_id=row.version_id,
        row=ManifestChunk(
            chunk_id=ChunkId(row.chunk_id),
            article_path=row.article_path,
            position=row.position,
            total=row.total,
            prev_chunk_id=None if row.prev_chunk_id is None else ChunkId(row.prev_chunk_id),
            next_chunk_id=None if row.next_chunk_id is None else ChunkId(row.next_chunk_id),
            tags=tuple(json.loads(row.tags)),
            chunk_set=(row.blob_sha, row.config_hash),
        ),
        chunk=Chunk(
            heading_path=tuple(json.loads(row.heading_path)),
            occurrence_index=row.occurrence_index,
            part=row.part,
            content=row.content,
            content_hash=row.content_hash,
            anchor=row.anchor,
            code_languages=tuple(json.loads(row.code_languages)),
            headings=stored_headings(row.headings),
        ),
    )


def headings_json(headings: tuple[ChunkHeading, ...] | None) -> str | None:
    """Encode a chunk's heading records for the ``headings`` column.

    Args:
        headings: The records, or ``None`` when they were not recorded.

    Returns:
        A JSON list of ``[heading path, anchor, starts chunk]``, or ``None``.
    """
    if headings is None:
        return None
    return json.dumps([[h.heading_path, h.anchor, h.starts_chunk] for h in headings])


def stored_headings(stored: str | None) -> tuple[ChunkHeading, ...] | None:
    """Decode the ``headings`` column.

    Args:
        stored: The column's value.

    Returns:
        The records, or ``None`` for a chunk stored before they were recorded.
    """
    if stored is None:
        return None
    return tuple(
        ChunkHeading(heading_path=tuple(path), anchor=anchor, starts_chunk=starts)
        for path, anchor, starts in json.loads(stored)
    )


def indexed_manifest(row: Row[Any]) -> IndexedManifest:
    """Map a ``retrieval_indexed_manifests`` row.

    Args:
        row: The row.

    Returns:
        The indexed manifest.
    """
    return IndexedManifest(
        manifest_id=row.manifest_id,
        version_id=row.version_id,
        library=row.library,
        indexed_at=datetime.fromisoformat(row.indexed_at),
    )
