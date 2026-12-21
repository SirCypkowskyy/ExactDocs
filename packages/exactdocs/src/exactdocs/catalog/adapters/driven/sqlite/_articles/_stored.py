"""``SqliteStoredArticles``: stored articles found by path and blob SHA."""

from collections.abc import Callable, Collection, Sequence
from dataclasses import dataclass

from sqlalchemy import Row, Select, select
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from exactdocs.catalog.adapters.driven.sqlite._articles._lookups import (
    in_library,
    in_manifest,
    stored_texts,
)
from exactdocs.catalog.adapters.driven.sqlite._rows import as_entry
from exactdocs.catalog.adapters.driven.sqlite._tables import manifests
from exactdocs.catalog.constants import _FILES_PER_QUERY
from exactdocs.catalog.kinds import ManifestState
from exactdocs.catalog.models import LibraryId, ManifestId, StoredArticle, VersionRef


@dataclass(frozen=True, slots=True, kw_only=True)
class SqliteStoredArticles:
    """Implements ``ports.driven.StoredArticleFinder`` on the catalog's SQLite tables."""

    engine: AsyncEngine
    """The database holding the catalog's tables (SQLite or PostgreSQL)."""

    async def find_articles(
        self,
        library_id: LibraryId,
        ref: VersionRef | None,
        content_version: int,
        files: Collection[tuple[str, str]],
    ) -> Sequence[StoredArticle]:
        """Look in the version's active manifest first, then in the library's other manifests.

        The first lookup goes by primary key (manifest, path): a re-sync finds most of its
        unchanged files there. The rest go by blob SHA through
        ``ix_catalog_manifest_entries_content`` (blob_sha, content_version; it exists for the
        garbage collection), one manifest per file (``LIMIT 1``), never once per manifest that
        holds them. Texts are read once per blob.

        Args:
            library_id: The library.
            ref: The version being imported, looked in first; ``None``: none.
            content_version: The parser version the texts must be stored by.
            files: The files, as ``(path, blob SHA)``.

        Returns:
            One stored article per file found.
        """
        asked = set(files)
        found: dict[tuple[str, str], Row] = {}
        async with self.engine.connect() as connection:
            if ref is not None:
                active = await connection.scalar(
                    select(manifests.c.id).where(
                        manifests.c.library_id == library_id.value,
                        manifests.c.ref == ref.value,
                        manifests.c.state == ManifestState.ACTIVE.value,
                    )
                )
                if active is not None:
                    await self._collect(
                        connection, found, list(asked), in_manifest(active, content_version)
                    )
            rest = [key for key in asked if key not in found]
            if rest:
                await self._collect(
                    connection, found, rest, in_library(library_id, content_version)
                )
            texts = await stored_texts(connection, {sha for _, sha in found}, content_version)
        return [
            StoredArticle(
                manifest_id=ManifestId(row.id),
                commit_sha=row.commit_sha,
                entry=as_entry(row),
                content=texts[row.blob_sha],
            )
            for row in found.values()
        ]

    @staticmethod
    async def _collect(
        connection: AsyncConnection,
        found: dict[tuple[str, str], Row],
        files: Sequence[tuple[str, str]],
        query: Callable[[Sequence[tuple[str, str]]], Select],
    ) -> None:
        """Run ``query`` over the files in batches, keeping the first row found per file.

        Args:
            connection: The open connection.
            found: The rows found so far, by ``(path, blob SHA)``; filled in place.
            files: The files to look up, as ``(path, blob SHA)``.
            query: Builds the statement for one batch.
        """
        for start in range(0, len(files), _FILES_PER_QUERY):
            rows = await connection.execute(query(files[start : start + _FILES_PER_QUERY]))
            for row in rows.all():
                found.setdefault((row.path, row.blob_sha), row)
