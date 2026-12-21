"""``ManifestRenames``: the renames stored with a manifest."""

from collections.abc import Sequence
from dataclasses import dataclass

from sqlalchemy import ColumnElement, delete, insert, select, update

from exactdocs.catalog.adapters.driven.sqlite._manifests._entries import ManifestEntries
from exactdocs.catalog.adapters.driven.sqlite._rows import as_rename
from exactdocs.catalog.adapters.driven.sqlite._tables import (
    manifest_entries,
    manifest_renames,
    manifests,
)
from exactdocs.catalog.models import ManifestId, ManifestRename, RenameDirection, VersionRef


@dataclass(frozen=True, slots=True, kw_only=True)
class ManifestRenames(ManifestEntries):
    """The renames stored with a manifest: followed one at a time, listed, or replaced."""

    async def find_rename(
        self,
        manifest_id: ManifestId,
        path: str,
        direction: RenameDirection = RenameDirection.FORWARD,
    ) -> ManifestRename | None:
        """Return the rename of the old path, or (``BACK``) the first one into the new path.

        Args:
            manifest_id: The manifest.
            path: The old path (``FORWARD``) or the new one (``BACK``).
            direction: Which way to follow the path.

        Returns:
            The rename, or ``None``.
        """
        back = direction is RenameDirection.BACK
        column = manifest_renames.c.new_path if back else manifest_renames.c.old_path
        return await self._one_rename(manifest_id, column == path)

    async def list_renames(
        self, manifest_id: ManifestId, *, limit: int
    ) -> Sequence[ManifestRename]:
        """Return up to ``limit`` renames of the manifest, sorted by old path.

        Args:
            manifest_id: The manifest.
            limit: The most renames returned.

        Returns:
            The renames, sorted by old path.
        """
        async with self.engine.connect() as connection:
            rows = await connection.execute(
                select(manifest_renames)
                .where(manifest_renames.c.manifest_id == manifest_id)
                .order_by(manifest_renames.c.old_path)
                .limit(limit)
            )
            return tuple(as_rename(row) for row in rows)

    async def _one_rename(
        self, manifest_id: ManifestId, *where: ColumnElement[bool]
    ) -> ManifestRename | None:
        """Read the first rename of the manifest, by old path, that matches.

        Args:
            manifest_id: The manifest.
            where: More conditions on the renames table.

        Returns:
            The rename, or ``None``.
        """
        async with self.engine.connect() as connection:
            row = (
                await connection.execute(
                    select(manifest_renames)
                    .where(manifest_renames.c.manifest_id == manifest_id, *where)
                    .order_by(manifest_renames.c.old_path)
                    .limit(1)
                )
            ).first()
        return None if row is None else as_rename(row)

    async def replace_renames(
        self,
        manifest_id: ManifestId,
        renames: Sequence[ManifestRename],
        *,
        renamed_from: VersionRef | None,
    ) -> None:
        """Delete the manifest's renames, then add those into its entries; one transaction.

        Args:
            manifest_id: The manifest.
            renames: The new rename map.
            renamed_from: The version the map was detected against.
        """
        wanted = sorted({r.new_path for r in renames})
        async with self._write() as connection:
            await connection.execute(
                update(manifests)
                .where(manifests.c.id == manifest_id)
                .values(renamed_from=None if renamed_from is None else renamed_from.value)
            )
            await connection.execute(
                delete(manifest_renames).where(manifest_renames.c.manifest_id == manifest_id)
            )
            paths: set[str] = set()
            for start in range(0, len(wanted), 500):  # stay under SQLite's bound-variable limit
                rows = await connection.execute(
                    select(manifest_entries.c.path).where(
                        manifest_entries.c.manifest_id == manifest_id,
                        manifest_entries.c.path.in_(wanted[start : start + 500]),
                    )
                )
                paths.update(row.path for row in rows)
            kept: dict[str, ManifestRename] = {}
            for r in renames:
                if r.new_path in paths:
                    kept.setdefault(r.old_path, r)
            if kept:
                await connection.execute(
                    insert(manifest_renames),
                    [
                        {
                            "manifest_id": manifest_id,
                            "old_path": r.old_path,
                            "from_ref": r.from_ref.value,
                            "new_path": r.new_path,
                            "similarity": r.similarity,
                        }
                        for r in kept.values()
                    ],
                )
