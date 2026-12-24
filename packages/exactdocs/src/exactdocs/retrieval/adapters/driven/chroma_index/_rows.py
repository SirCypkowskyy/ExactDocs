"""One chunk's record in Chroma: its ID, tag keys and metadata."""

import uuid

from exactdocs.retrieval.constants._vector_databases import (
    CHROMA_RECORD_NAMESPACE,
    CHROMA_TAG_PREFIX,
)
from exactdocs.retrieval.models import (
    IndexEntry,
)


def record_id(manifest_id: str, chunk_id: str) -> str:
    """Return the ID of a chunk's record in a version: the same every time it is written.

    Args:
        manifest_id: The version's manifest.
        chunk_id: The chunk.

    Returns:
        A UUID (v5), as text.
    """
    return str(uuid.uuid5(CHROMA_RECORD_NAMESPACE, f"{manifest_id}\n{chunk_id}"))


def tag_key(tag: str) -> str:
    """Name the metadata key that marks a record's article as carrying a tag (value ``true``).

    One key per tag, not a list: Chroma 1.5.9's list metadata reads back (and, over HTTP, is
    filtered by) list values of other records; a scalar key never is.

    Args:
        tag: The tag, normalized.

    Returns:
        ``tag:<tag>``.
    """
    return f"{CHROMA_TAG_PREFIX}{tag}"


def record_metadata(entry: IndexEntry) -> dict[str, str | bool]:
    """Make a record's metadata: what searches filter on, and where the chunk comes from.

    Scalars only (see ``tag_key``); the headings are one text, joined by `` > ``.

    Args:
        entry: The entry.

    Returns:
        The metadata.
    """
    found: dict[str, str | bool] = {
        "manifest_id": entry.manifest_id,
        "library": entry.library,
        "version_id": entry.version_id,
        "chunk_id": entry.chunk_id,
        "article_path": entry.article_path,
        "headings": " > ".join(entry.heading_path),
    }
    found.update(dict.fromkeys(map(tag_key, entry.tags), True))
    return found
