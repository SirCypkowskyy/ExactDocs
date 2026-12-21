"""``SqliteImportedTags``: the imported tags of a manifest's articles, rewritten in place."""

from collections.abc import Mapping
from dataclasses import dataclass, replace

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncEngine

from exactdocs.catalog.adapters.driven.sqlite._rows import as_entry, tag_columns
from exactdocs.catalog.adapters.driven.sqlite._tables import manifest_entries
from exactdocs.catalog.constants import _PATHS_PER_QUERY
from exactdocs.catalog.models import ImportedTags, ManifestId


@dataclass(frozen=True, slots=True, kw_only=True)
class SqliteImportedTags:
    """Implements ``ports.driven.ImportedTagWriter`` on the catalog's SQLite tables."""

    engine: AsyncEngine
    """The database holding the catalog's tables (SQLite or PostgreSQL)."""

    async def set_imported_tags(
        self, manifest_id: ManifestId, tags: Mapping[str, ImportedTags]
    ) -> Mapping[str, tuple[str, ...]]:
        """Read the named entries in batches, write those whose tags change; one transaction.

        Every named entry is reported, changed or not (see the port). Tags whose sources were
        not recorded get them here, even when the tags themselves stay.

        Args:
            manifest_id: The manifest.
            tags: The new imported tags with their sources, by path.

        Returns:
            The tags of each given entry the manifest has, by path.
        """
        entries = manifest_entries.c
        paths = list(tags)
        touched: dict[str, tuple[str, ...]] = {}
        # BEGIN IMMEDIATE, as in ``SqliteManifestRepository._write``: it reads, then writes.
        async with self.engine.execution_options(begin_immediate=True).begin() as connection:
            for start in range(0, len(paths), _PATHS_PER_QUERY):
                rows = await connection.execute(
                    select(manifest_entries).where(
                        entries.manifest_id == manifest_id,
                        entries.path.in_(paths[start : start + _PATHS_PER_QUERY]),
                    )
                )
                for row in rows.all():
                    before = as_entry(row)
                    wanted = tags[before.path]
                    after = replace(before, tags=wanted.tags, sources=wanted.sources)
                    touched[after.path] = after.all_tags
                    if after.imported != before.imported:
                        await connection.execute(
                            update(manifest_entries)
                            .where(entries.manifest_id == manifest_id, entries.path == after.path)
                            .values(**tag_columns(after))
                        )
        return touched
