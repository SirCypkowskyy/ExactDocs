"""The queries that find stored articles by path and blob SHA, and read their texts."""

from collections.abc import Callable, Collection, Sequence

from sqlalchemy import Select, Text, and_, column, select, tuple_, values
from sqlalchemy.ext.asyncio import AsyncConnection

from exactdocs.catalog.adapters.driven.sqlite._tables import (
    article_contents,
    manifest_entries,
    manifests,
)
from exactdocs.catalog.constants import _PATHS_PER_QUERY
from exactdocs.catalog.models import LibraryId


def in_manifest(
    manifest_id: str, content_version: int
) -> Callable[[Sequence[tuple[str, str]]], Select]:
    """Entries of one manifest, by primary key: ``(manifest_id, path)``.

    Args:
        manifest_id: The manifest.
        content_version: The parser version the texts must be stored by.

    Returns:
        Builds the statement for one batch of files.
    """
    entries = manifest_entries.c

    def query(files: Sequence[tuple[str, str]]) -> Select:
        """Select the batch's entries of the manifest, with the manifest's ID and commit.

        Args:
            files: The batch, as ``(path, blob SHA)``.

        Returns:
            The statement.
        """
        return (
            select(manifests.c.id, manifests.c.commit_sha, manifest_entries)
            .select_from(manifests.join(manifest_entries, entries.manifest_id == manifests.c.id))
            .where(
                manifests.c.id == manifest_id,
                entries.content_version == content_version,
                entries.path.in_({path for path, _ in files}),
                tuple_(entries.path, entries.blob_sha).in_(files),
            )
        )

    return query


def in_library(
    library_id: LibraryId, content_version: int
) -> Callable[[Sequence[tuple[str, str]]], Select]:
    """One entry per file among the library's manifests: the first one found by blob SHA.

    Each file picks one manifest with a correlated ``LIMIT 1`` over
    ``ix_catalog_manifest_entries_content``, so a file the library holds in hundreds of
    manifests costs one index probe, not one row per manifest.

    Args:
        library_id: The library.
        content_version: The parser version the texts must be stored by.

    Returns:
        Builds the statement for one batch of files.
    """
    entries = manifest_entries.c

    def query(files: Sequence[tuple[str, str]]) -> Select:
        """Select one entry per file of the batch, with its manifest's ID and commit.

        Args:
            files: The batch, as ``(path, blob SHA)``.

        Returns:
            The statement.
        """
        # A CTE: SQLite cannot name the columns of a VALUES subquery (``AS wanted (path, ...)``).
        wanted = (
            values(column("path", Text), column("blob_sha", Text), name="wanted")
            .data(list(files))
            .cte("wanted")
        )
        pick = (
            select(entries.manifest_id)
            .select_from(manifest_entries.join(manifests, manifests.c.id == entries.manifest_id))
            .where(
                entries.blob_sha == wanted.c.blob_sha,
                entries.content_version == content_version,
                entries.path == wanted.c.path,
                manifests.c.library_id == library_id.value,
            )
            .limit(1)
            .scalar_subquery()
        )
        first = select(wanted.c.path, wanted.c.blob_sha, pick.label("manifest_id")).subquery()
        return select(manifests.c.id, manifests.c.commit_sha, manifest_entries).select_from(
            first.join(
                manifest_entries,
                and_(
                    entries.manifest_id == first.c.manifest_id,
                    entries.path == first.c.path,
                ),
            ).join(manifests, manifests.c.id == entries.manifest_id)
        )

    return query


async def stored_texts(
    connection: AsyncConnection, shas: Collection[str], content_version: int
) -> dict[str, str]:
    """Read the texts of these blobs, in batches.

    Args:
        connection: The open connection.
        shas: The blob SHAs.
        content_version: The parser version the texts must be stored by.

    Returns:
        The text of each blob found, by blob SHA.
    """
    asked, texts = list(shas), {}
    for start in range(0, len(asked), _PATHS_PER_QUERY):
        rows = await connection.execute(
            select(article_contents.c.blob_sha, article_contents.c.content).where(
                article_contents.c.content_version == content_version,
                article_contents.c.blob_sha.in_(asked[start : start + _PATHS_PER_QUERY]),
            )
        )
        texts |= {row.blob_sha: row.content for row in rows.all()}
    return texts
