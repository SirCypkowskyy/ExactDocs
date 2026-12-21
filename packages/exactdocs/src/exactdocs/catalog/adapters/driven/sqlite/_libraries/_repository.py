"""``SqliteLibraryRepository``: the writes of libraries, their versions, settings and tags."""

import json
from collections.abc import Sequence
from dataclasses import dataclass

from sqlalchemy import case, delete, exists, insert, select, update
from sqlalchemy.exc import IntegrityError

from exactdocs.catalog.adapters.driven.sqlite._libraries._reads import LibraryReads
from exactdocs.catalog.adapters.driven.sqlite._rows import (
    conflict_insert,
    insert_versions,
    library_values,
    settings_document,
)
from exactdocs.catalog.adapters.driven.sqlite._tables import (
    libraries,
    library_versions,
    manual_tags,
)
from exactdocs.catalog.errors import LibraryAlreadyExistsError
from exactdocs.catalog.models import Library, LibraryId, LibrarySettings, ManualTags, VersionRef


@dataclass(frozen=True, slots=True, kw_only=True)
class SqliteLibraryRepository(LibraryReads):
    """Implements ``ports.driven.LibraryRepository`` with SQLAlchemy Core on SQLite."""

    async def add(self, library: Library) -> None:
        """Insert the library; the primary key decides whether the ID is taken.

        Args:
            library: The new library.

        Raises:
            LibraryAlreadyExistsError: The library ID is taken.
        """
        try:
            async with self.engine.begin() as connection:
                await connection.execute(
                    insert(libraries).values(id=library.id.value, **library_values(library))
                )
                await insert_versions(connection, library)
        except IntegrityError:
            raise LibraryAlreadyExistsError(library.id.value) from None

    async def delete(self, library_id: LibraryId) -> None:
        """Remove the library; its versions and manifests go with it (foreign keys cascade).

        Args:
            library_id: The library.
        """
        async with self.engine.begin() as connection:
            await connection.execute(delete(libraries).where(libraries.c.id == library_id.value))

    async def save(self, library: Library) -> None:
        """Store the library; versions it already has are kept as they are, new ones are added.

        Activating a manifest also writes version rows, so a library saved from an older read
        must not overwrite or drop them: existing rows are left alone (insert or ignore).

        Args:
            library: The library, with its versions.
        """
        async with self.engine.begin() as connection:
            values = library_values(library)
            await connection.execute(
                conflict_insert(connection, libraries)
                .values(id=library.id.value, **values)
                .on_conflict_do_update(index_elements=[libraries.c.id], set_=values)
            )
            await insert_versions(connection, library)

    async def set_settings(self, library_id: LibraryId, settings: LibrarySettings) -> None:
        """Update only the settings column.

        Args:
            library_id: The library.
            settings: The new settings.
        """
        async with self.engine.begin() as connection:
            await connection.execute(
                update(libraries)
                .where(libraries.c.id == library_id.value)
                .values(settings=settings_document.dump_json(settings).decode())
            )

    async def set_text(
        self, library_id: LibraryId, *, title: str | None, description: str | None
    ) -> None:
        """Update only the given columns and their edited flags.

        Args:
            library_id: The library.
            title: The new title; ``None`` leaves it.
            description: The new description; ``None`` leaves it.
        """
        values: dict[str, str | bool] = {}
        if title is not None:
            values |= {"title": title, "title_edited": True}
        if description is not None:
            values |= {"description": description, "description_edited": True}
        if not values:
            return
        async with self.engine.begin() as connection:
            await connection.execute(
                update(libraries).where(libraries.c.id == library_id.value).values(**values)
            )

    async def pin_default(self, library_id: LibraryId, ref: VersionRef | None) -> bool:
        """One UPDATE; with a ref it applies only while that version row exists.

        Args:
            library_id: The library.
            ref: The exact ref to pin; ``None`` unpins.

        Returns:
            Whether anything was written.
        """
        where = [libraries.c.id == library_id.value]
        if ref is not None:
            where.append(
                exists().where(
                    library_versions.c.library_id == library_id.value,
                    library_versions.c.ref == ref.value,
                )
            )
        async with self.engine.begin() as connection:
            done = await connection.execute(
                update(libraries)
                .where(*where)
                .values(pinned_version=None if ref is None else ref.value)
            )
        return done.rowcount > 0

    async def follow_readme(
        self, library_id: LibraryId, *, title: str, description: str, rules: Sequence[str]
    ) -> None:
        """One UPDATE that keeps every field whose edited flag is set, and sets the rules.

        Args:
            library_id: The library.
            title: The title, unless a user edited it.
            description: The description, unless a user edited it.
            rules: The library's rules.
        """
        async with self.engine.begin() as connection:
            await connection.execute(
                update(libraries)
                .where(libraries.c.id == library_id.value)
                .values(
                    title=case((libraries.c.title_edited, libraries.c.title), else_=title),
                    description=case(
                        (libraries.c.description_edited, libraries.c.description),
                        else_=description,
                    ),
                    rules=json.dumps(list(rules)),
                )
            )

    async def set_manual_tags(self, library_id: LibraryId, tags: ManualTags) -> None:
        """Upsert the path's row, or delete it for no tags; the library's row must exist.

        Args:
            library_id: The library.
            tags: The path and its new tags.
        """
        where = (manual_tags.c.library_id == library_id.value, manual_tags.c.path == tags.path)
        async with self.engine.begin() as connection:
            if not tags.tags:
                await connection.execute(delete(manual_tags).where(*where))
                return
            known = select(libraries.c.id).where(libraries.c.id == library_id.value)
            if (await connection.execute(known)).first() is None:
                return
            values = {"tags": json.dumps(tags.tags)}
            await connection.execute(
                conflict_insert(connection, manual_tags)
                .values(library_id=library_id.value, path=tags.path, **values)
                .on_conflict_do_update(
                    index_elements=[manual_tags.c.library_id, manual_tags.c.path], set_=values
                )
            )
