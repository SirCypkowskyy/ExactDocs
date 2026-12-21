"""``LibraryReads``: the libraries with their versions, and their manual tags, as read from SQL."""

import json
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import ColumnElement, select
from sqlalchemy.ext.asyncio import AsyncEngine

from exactdocs.catalog.adapters.driven.sqlite._rows import origin, settings_document
from exactdocs.catalog.adapters.driven.sqlite._tables import (
    libraries,
    library_logos,
    library_versions,
    manual_tags,
)
from exactdocs.catalog.models import HostKind, Library, LibraryId, RefKind, Version, VersionRef

_library_columns = (
    libraries.c.id,
    libraries.c.title,
    libraries.c.description,
    libraries.c.source_url,
    libraries.c.host,
    libraries.c.default_branch,
    libraries.c.settings,
    libraries.c.title_edited,
    libraries.c.description_edited,
    libraries.c.pinned_version,
    libraries.c.rules,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class LibraryReads:
    """The reads of the library repository: libraries with their versions, and manual tags."""

    engine: AsyncEngine
    """The database holding the catalog's tables (SQLite or PostgreSQL)."""

    async def list_all(self) -> Sequence[Library]:
        """Return every library.

        Returns:
            The libraries with their versions.
        """
        return await self._load()

    async def get(self, library_id: LibraryId) -> Library | None:
        """Return the library with this ID, or ``None``.

        Args:
            library_id: The library ID.

        Returns:
            The library with its versions, or ``None``.
        """
        found = await self._load(libraries.c.id == library_id.value)
        return next(iter(found), None)

    async def get_manual_tags(self, library_id: LibraryId) -> Mapping[str, tuple[str, ...]]:
        """Return the library's manual tags by path.

        Args:
            library_id: The library.

        Returns:
            The manual tags, by the path they were set on.
        """
        query = select(manual_tags.c.path, manual_tags.c.tags).where(
            manual_tags.c.library_id == library_id.value
        )
        async with self.engine.connect() as connection:
            rows = await connection.execute(query)
            return {row.path: tuple(json.loads(row.tags)) for row in rows}

    async def _load(self, *where: ColumnElement[bool]) -> Sequence[Library]:
        """Read the libraries that match, with their versions, in one connection.

        Args:
            where: Conditions on the libraries table; none reads every library.

        Returns:
            The libraries.
        """
        chosen = select(libraries.c.id).where(*where)
        query = (
            select(*_library_columns, library_logos.c.digest)
            .select_from(libraries.outerjoin(library_logos))
            .where(*where)
        )
        async with self.engine.connect() as connection:
            rows = (await connection.execute(query)).all()
            version_rows = (
                await connection.execute(
                    select(library_versions).where(library_versions.c.library_id.in_(chosen))
                )
            ).all()
        versions: defaultdict[str, set[Version]] = defaultdict(set)
        for row in version_rows:
            versions[row.library_id].add(
                Version(
                    ref=VersionRef(row.ref),
                    kind=RefKind(row.kind),
                    commit_sha=row.commit_sha,
                    imported_at=datetime.fromisoformat(row.imported_at),
                    origin=origin(row.origin),
                )
            )
        return tuple(
            Library(
                id=LibraryId(row.id),
                title=row.title,
                description=row.description,
                source_url=row.source_url,
                host=HostKind(row.host),
                default_branch=VersionRef(row.default_branch) if row.default_branch else None,
                settings=settings_document.validate_json(row.settings),
                versions=frozenset(versions[row.id]),
                title_edited=row.title_edited,
                description_edited=row.description_edited,
                pinned_version=VersionRef(row.pinned_version) if row.pinned_version else None,
                rules=tuple(json.loads(row.rules)),
                logo=row.digest,
            )
            for row in rows
        )
