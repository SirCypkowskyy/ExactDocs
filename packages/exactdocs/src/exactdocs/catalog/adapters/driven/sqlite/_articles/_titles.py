"""``SqliteArticleTitles``: article titles looked up by path."""

from collections.abc import Collection, Mapping
from dataclasses import dataclass
from itertools import batched

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncEngine

from exactdocs.catalog.adapters.driven.sqlite._tables import manifest_entries
from exactdocs.catalog.constants import _PATHS_PER_QUERY
from exactdocs.catalog.models import ManifestId


@dataclass(frozen=True, slots=True, kw_only=True)
class SqliteArticleTitles:
    """Implements ``ports.driven.ArticleTitleFinder`` on ``catalog_manifest_entries``."""

    engine: AsyncEngine
    """The database."""

    async def titles(self, manifest_id: ManifestId, paths: Collection[str]) -> Mapping[str, str]:
        """Return the titles of these paths of the manifest: one ``IN`` query per batch.

        Args:
            manifest_id: The manifest.
            paths: The article paths.

        Returns:
            The title of each path found.
        """
        found: dict[str, str] = {}
        async with self.engine.connect() as connection:
            for batch in batched(sorted(set(paths)), _PATHS_PER_QUERY, strict=False):
                rows = await connection.execute(
                    select(manifest_entries.c.path, manifest_entries.c.title).where(
                        manifest_entries.c.manifest_id == manifest_id,
                        manifest_entries.c.path.in_(batch),
                    )
                )
                found |= {row.path: row.title for row in rows}
        return found
