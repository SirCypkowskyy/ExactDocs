"""``SqliteLibraryLogos``: each library's logo, one row per library."""

from dataclasses import dataclass

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncEngine

from exactdocs.catalog.adapters.driven.sqlite._rows import conflict_insert
from exactdocs.catalog.adapters.driven.sqlite._tables import libraries, library_logos
from exactdocs.catalog.models import LibraryId, LibraryLogo, VersionRef


@dataclass(frozen=True, slots=True, kw_only=True)
class SqliteLibraryLogos:
    """Implements ``ports.driven.LibraryLogos``: one row per library, deleted with it (#504)."""

    engine: AsyncEngine
    """The database holding the catalog's tables (SQLite or PostgreSQL)."""

    async def get(self, library_id: LibraryId) -> LibraryLogo | None:
        """Return the library's logo.

        Args:
            library_id: The library.

        Returns:
            The logo, or ``None``.
        """
        query = select(library_logos).where(library_logos.c.library_id == library_id.value)
        async with self.engine.connect() as connection:
            row = (await connection.execute(query)).first()
        if row is None:
            return None
        return LibraryLogo(
            content_type=row.content_type,
            data=bytes(row.data),
            path=row.path,
            ref=VersionRef(row.ref),
        )

    async def put(self, library_id: LibraryId, logo: LibraryLogo) -> None:
        """Upsert the library's row; nothing is written when the library's row is gone.

        Args:
            library_id: The library.
            logo: Its new logo.
        """
        values = {
            "digest": logo.digest,
            "content_type": logo.content_type,
            "data": logo.data,
            "path": logo.path,
            "ref": logo.ref.value,
        }
        try:
            # BEGIN IMMEDIATE, as in ``SqliteManifestRepository._write``: it reads, then writes.
            async with self.engine.execution_options(begin_immediate=True).begin() as connection:
                known = select(libraries.c.id).where(libraries.c.id == library_id.value)
                if (await connection.execute(known)).first() is None:
                    return
                await connection.execute(
                    conflict_insert(connection, library_logos)
                    .values(library_id=library_id.value, **values)
                    .on_conflict_do_update(index_elements=[library_logos.c.library_id], set_=values)
                )
        except IntegrityError:  # the library was removed in between: nothing to keep it for
            return

    async def remove(self, library_id: LibraryId) -> None:
        """Delete the library's row, if any.

        Args:
            library_id: The library.
        """
        async with self.engine.begin() as connection:
            await connection.execute(
                delete(library_logos).where(library_logos.c.library_id == library_id.value)
            )
