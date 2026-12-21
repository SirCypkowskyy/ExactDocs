"""``ManifestStore``: manifests read by ID or version, and the repository's write transaction."""

from collections.abc import Collection, Mapping, Sequence
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass

from sqlalchemy import ColumnElement, select, tuple_
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from exactdocs.catalog.adapters.driven.sqlite._rows import as_manifest
from exactdocs.catalog.adapters.driven.sqlite._tables import manifests
from exactdocs.catalog.kinds import ManifestState
from exactdocs.catalog.models import LibraryId, Manifest, ManifestId, VersionRef


@dataclass(frozen=True, slots=True, kw_only=True)
class ManifestStore:
    """Manifests by ID or version, and the write transaction the repository's writes share."""

    engine: AsyncEngine
    """The database holding the catalog's tables (SQLite or PostgreSQL)."""

    def _write(self) -> AbstractAsyncContextManager[AsyncConnection]:
        """Open a write transaction that takes the write lock up front.

        Returns:
            The transaction, as an async context manager yielding its connection.
        """
        # BEGIN IMMEDIATE: a transaction that reads before it writes takes the write lock up
        # front instead of failing with "database is locked" when it upgrades later.
        return self.engine.execution_options(begin_immediate=True).begin()

    async def get(self, manifest_id: ManifestId) -> Manifest | None:
        """Return the manifest without its entries, or ``None``.

        Args:
            manifest_id: The manifest.

        Returns:
            The manifest, or ``None``.
        """
        return await self._load(manifests.c.id == manifest_id)

    async def get_many(self, manifest_ids: Collection[ManifestId]) -> Mapping[ManifestId, Manifest]:
        """Return the manifests (without entries) that exist, by ID; unknown IDs are left out.

        Args:
            manifest_ids: The manifests.

        Returns:
            The manifests found, by ID.
        """
        ids = list(manifest_ids)
        found: dict[ManifestId, Manifest] = {}
        async with self.engine.connect() as connection:
            for start in range(0, len(ids), 500):  # stay under SQLite's bound-variable limit
                query = select(manifests).where(manifests.c.id.in_(ids[start : start + 500]))
                for row in await connection.execute(query):
                    found[ManifestId(row.id)] = as_manifest(row)
        return found

    async def get_active(self, library_id: LibraryId, ref: VersionRef) -> Manifest | None:
        """Return the version's active manifest without its entries, or ``None``.

        Args:
            library_id: The library.
            ref: The exact ref.

        Returns:
            The active manifest, or ``None``.
        """
        return await self._load(
            manifests.c.library_id == library_id.value,
            manifests.c.ref == ref.value,
            manifests.c.state == ManifestState.ACTIVE.value,
        )

    async def list_live(self, library_id: LibraryId) -> Sequence[Manifest]:
        """Return the library's pending and active manifests, without entries.

        Args:
            library_id: The library.

        Returns:
            The pending and active manifests.
        """
        query = select(manifests).where(
            manifests.c.library_id == library_id.value,
            manifests.c.state.in_([ManifestState.PENDING.value, ManifestState.ACTIVE.value]),
        )
        async with self.engine.connect() as connection:
            return tuple(as_manifest(row) for row in await connection.execute(query))

    async def get_active_many(
        self, versions: Sequence[tuple[LibraryId, VersionRef]]
    ) -> Mapping[tuple[LibraryId, VersionRef], Manifest]:
        """Return the active manifests (without entries) of these versions, by (library, ref).

        Args:
            versions: The versions, as ``(library, ref)``.

        Returns:
            The active manifests found, by version.
        """
        found: dict[tuple[LibraryId, VersionRef], Manifest] = {}
        async with self.engine.connect() as connection:
            for start in range(0, len(versions), 400):  # two bound variables per version
                batch = [(lib.value, ref.value) for lib, ref in versions[start : start + 400]]
                rows = await connection.execute(
                    select(manifests).where(
                        tuple_(manifests.c.library_id, manifests.c.ref).in_(batch),
                        manifests.c.state == ManifestState.ACTIVE.value,
                    )
                )
                for row in rows:
                    manifest = as_manifest(row)
                    found[manifest.library, manifest.ref] = manifest
        return found

    async def _load(self, *where: ColumnElement[bool]) -> Manifest | None:
        """Read the first manifest that matches, without its entries.

        Args:
            where: Conditions on the manifests table.

        Returns:
            The manifest, or ``None``.
        """
        async with self.engine.connect() as connection:
            row = (await connection.execute(select(manifests).where(*where))).first()
        if row is None:
            return None
        return as_manifest(row)
