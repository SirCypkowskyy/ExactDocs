"""Turn stored chunks into the rows an index and a chunk set hold."""

import hashlib
import json
from collections.abc import Sequence

from exactdocs.retrieval.errors import DuplicateChunkError
from exactdocs.retrieval.models import (
    ChunkId,
    ChunkSet,
    IndexedManifest,
    IndexEntry,
    ManifestChunk,
    StoredChunk,
)


def chunk_id(
    version_id: str,
    article_path: str,
    heading_path: Sequence[str],
    occurrence_index: int,
    content_hash: str,
    part: int = 0,
) -> ChunkId:
    """Return the ID of a chunk inside one version, a pure function of where and what it is.

    ``version_id`` is ``<library>/<ref>`` (`/acme/payments/main`). The same section of an
    unchanged article keeps its ID when the version moves to a new commit, and the same blob in
    another version gets another ID, so ``read_chunk`` names exactly one chunk. The fields are
    JSON-encoded so no separator can make two different inputs collide. ``part`` is in the payload
    only when it is above 0, so a chunk that is a whole section keeps the ID it had before
    sections could be split (#141).

    Args:
        version_id: ``<library>/<ref>``.
        article_path: The article's path.
        heading_path: The chunk's heading path.
        occurrence_index: Its section's index among sections with the same heading path.
        content_hash: Hash of the chunk's text.
        part: Its index among the parts of its section; 0 for a section not split.

    Returns:
        The chunk ID.
    """
    fields: list[object] = [
        version_id,
        article_path,
        list(heading_path),
        occurrence_index,
        content_hash,
    ]
    if part:
        fields.append(part)
    payload = json.dumps(fields, ensure_ascii=False, separators=(",", ":"))
    return ChunkId(hashlib.sha256(payload.encode()).hexdigest()[:32])


def index_entry(
    manifest: IndexedManifest, stored: StoredChunk, vector: tuple[float, ...] | None = None
) -> IndexEntry:
    """Make the external index entry of a stored chunk.

    Args:
        manifest: The chunk's manifest.
        stored: The chunk with its row.
        vector: Its vector, for a vector backend.

    Returns:
        The entry.
    """
    return IndexEntry(
        manifest_id=manifest.manifest_id,
        library=manifest.library,
        version_id=manifest.version_id,
        chunk_id=stored.row.chunk_id,
        article_path=stored.row.article_path,
        heading_path=stored.chunk.heading_path,
        content=stored.chunk.content,
        tags=stored.row.tags,
        vector=vector,
    )


def article_chunk_rows(
    version_id: str,
    article_path: str,
    chunk_set: ChunkSet,
    tags: tuple[str, ...],
) -> list[ManifestChunk]:
    """Return the rows one article contributes to a manifest, linked to their neighbours.

    Args:
        version_id: ``<library>/<ref>`` of the manifest's version.
        article_path: The article's path.
        chunk_set: The article's chunks.
        tags: The article's tags.

    Returns:
        One row per chunk, in reading order.

    Raises:
        DuplicateChunkError: Two chunks of the article would get the same ID.
    """
    ids = [
        chunk_id(
            version_id, article_path, c.heading_path, c.occurrence_index, c.content_hash, c.part
        )
        for c in chunk_set.chunks
    ]
    if len(set(ids)) != len(ids):
        raise DuplicateChunkError(article_path)
    return [
        ManifestChunk(
            chunk_id=id_,
            article_path=article_path,
            position=i,
            total=len(ids),
            prev_chunk_id=ids[i - 1] if i else None,
            next_chunk_id=ids[i + 1] if i + 1 < len(ids) else None,
            tags=tags,
            chunk_set=chunk_set.key,
        )
        for i, id_ in enumerate(ids)
    ]
