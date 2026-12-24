"""The join every chunk is read with, and slices for a long list of values."""

from typing import Any

from sqlalchemy import Select, select

from exactdocs.retrieval.adapters.driven.sqlite._tables import (
    chunks,
    indexed_manifests,
    manifest_chunks,
)


def stored_chunks() -> Select[Any]:
    """Manifest rows joined with their chunk and version, ready for a WHERE.

    Returns:
        The select, without a WHERE.
    """
    return select(manifest_chunks, chunks, indexed_manifests.c.version_id).select_from(
        manifest_chunks.join(
            indexed_manifests, indexed_manifests.c.manifest_id == manifest_chunks.c.manifest_id
        ).join(
            chunks,
            (chunks.c.blob_sha == manifest_chunks.c.blob_sha)
            & (chunks.c.config_hash == manifest_chunks.c.config_hash)
            & (chunks.c.position == manifest_chunks.c.position),
        )
    )


def batches(items: list[str], size: int = 500) -> list[list[str]]:
    """Slices small enough for SQLite's bound-variable limit.

    Args:
        items: The values to bind.
        size: The most values per slice.

    Returns:
        The slices, in order.
    """
    return [items[i : i + size] for i in range(0, len(items), size)]
