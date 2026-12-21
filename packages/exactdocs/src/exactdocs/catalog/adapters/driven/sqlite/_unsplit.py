"""The catalog's adapters on SQLAlchemy Core, for SQLite and PostgreSQL alike.

The adapters not cut into one module each yet, behind the package's re-exports (#1038 cuts them).
"""

import json
from collections import defaultdict
from collections.abc import Callable, Collection, Mapping, Sequence
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass, replace
from datetime import datetime
from itertools import batched
from typing import Any

from sqlalchemy import (
    ColumnElement,
    Row,
    Select,
    and_,
    case,
    delete,
    exists,
    func,
    insert,
    literal,
    or_,
    select,
    text,
    tuple_,
    update,
)
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from exactdocs.catalog.adapters.driven.sqlite._article_lookups import (
    in_library,
    in_manifest,
    stored_texts,
)
from exactdocs.catalog.adapters.driven.sqlite._rows import (
    as_entry,
    as_manifest,
    as_rename,
    conflict_insert,
    insert_versions,
    iso,
    library_values,
    origin,
    settings_document,
    stored_version,
    tag_columns,
)
from exactdocs.catalog.adapters.driven.sqlite._tables import (
    article_contents,
    image_blobs,
    libraries,
    library_logos,
    library_versions,
    manifest_entries,
    manifest_images,
    manifest_instructions,
    manifest_renames,
    manifests,
    manual_tags,
)
from exactdocs.catalog.adapters.driven.sqlite._tags import tag_condition, tag_dialect
from exactdocs.catalog.constants import _FILES_PER_QUERY, _PATHS_PER_QUERY
from exactdocs.catalog.errors import (
    LibraryAlreadyExistsError,
    LibraryNotFoundError,
    ManifestNotFoundError,
    ManifestNotPendingError,
    ManifestOutdatedError,
    StoredContentOutdatedError,
    VersionNotFoundError,
)
from exactdocs.catalog.kinds import ManifestState
from exactdocs.catalog.models import (
    ContentKey,
    GarbageCollected,
    HostKind,
    ImportedTags,
    Library,
    LibraryId,
    LibraryLogo,
    LibrarySettings,
    Manifest,
    ManifestEntry,
    ManifestId,
    ManifestInstruction,
    ManifestRename,
    ManualTag,
    ManualTags,
    RefKind,
    RenameDirection,
    StoredArticle,
    StoredImage,
    TagSelection,
    Version,
    VersionRef,
)
from exactdocs_kernel import Sort, SortValue, like_pattern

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
class SqliteLibraryRepository:
    """Implements ``ports.driven.LibraryRepository`` with SQLAlchemy Core on SQLite."""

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


_count_tags = {
    "sqlite": text(
        "SELECT tag.value AS name, COUNT(DISTINCT e.path) AS n"
        " FROM catalog_manifest_entries e, json_each(e.tags) AS tag"
        " WHERE e.manifest_id = :manifest_id"
        " GROUP BY tag.value ORDER BY n DESC, name LIMIT :limit"
    ),
    "postgresql": text(
        'SELECT tag COLLATE "C" AS name, COUNT(DISTINCT e.path) AS n'
        " FROM catalog_manifest_entries e, json_array_elements_text(e.tags::json) AS tag"
        " WHERE e.manifest_id = :manifest_id"
        ' GROUP BY tag COLLATE "C" ORDER BY n DESC, name LIMIT :limit'
    ),
}


@dataclass(frozen=True, slots=True, kw_only=True)
class SqliteManifestRepository:
    """Implements ``ports.driven.ManifestRepository`` with SQLAlchemy Core on SQLite."""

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

    async def add(
        self,
        manifest: Manifest,
        contents: Mapping[ContentKey, str],
        *,
        images: Mapping[str, StoredImage] | None = None,
        version_must_exist: bool = False,
    ) -> None:
        """Store a pending manifest, its texts and image blobs; stored ones stay as they are.

        Args:
            manifest: The pending manifest, with its entries and renames.
            contents: The article texts, by content key.
            images: The image bytes, by blob SHA.
            version_must_exist: Refuse unless the version is already imported.

        Raises:
            VersionNotFoundError: The library has no such version.
        """
        async with self._write() as connection:
            if version_must_exist:
                found = await connection.execute(
                    select(library_versions.c.ref).where(
                        library_versions.c.library_id == manifest.library.value,
                        library_versions.c.ref == manifest.ref.value,
                    )
                )
                if found.first() is None:
                    raise VersionNotFoundError(str(manifest.library), str(manifest.ref))
            if contents:
                await connection.execute(
                    conflict_insert(connection, article_contents).on_conflict_do_nothing(),
                    [
                        {"blob_sha": sha, "content_version": version, "content": text}
                        for (sha, version), text in contents.items()
                    ],
                )
            if images:
                await connection.execute(
                    conflict_insert(connection, image_blobs).on_conflict_do_nothing(),
                    [
                        {"blob_sha": sha, "content_type": i.content_type, "data": i.data}
                        for sha, i in images.items()
                    ],
                )
            await connection.execute(
                insert(manifests).values(
                    id=manifest.id,
                    library_id=manifest.library.value,
                    ref=manifest.ref.value,
                    kind=manifest.kind.value,
                    commit_sha=manifest.commit_sha,
                    state=manifest.state.value,
                    created_at=iso(manifest.created_at),
                    origin=manifest.origin.value,
                    renamed_from=None
                    if manifest.renamed_from is None
                    else manifest.renamed_from.value,
                )
            )
            if manifest.entries:
                await connection.execute(
                    insert(manifest_entries),
                    [
                        {
                            "manifest_id": manifest.id,
                            "path": e.path,
                            "blob_sha": e.blob_sha,
                            "content_version": e.content_version,
                            "title": e.title,
                            "front_matter": json.dumps(e.front_matter),
                            "size": e.size,
                        }
                        | tag_columns(e)
                        for e in manifest.entries
                    ],
                )
            if manifest.images:
                await connection.execute(
                    insert(manifest_images),
                    [
                        {"manifest_id": manifest.id, "path": i.path, "blob_sha": i.blob_sha}
                        for i in manifest.images
                    ],
                )

            if manifest.instructions:
                await connection.execute(
                    insert(manifest_instructions),
                    [
                        {"manifest_id": manifest.id, "path": i.path, "content": i.content}
                        for i in manifest.instructions
                    ],
                )
            if manifest.renames:
                await connection.execute(
                    insert(manifest_renames),
                    [
                        {
                            "manifest_id": manifest.id,
                            "old_path": r.old_path,
                            "from_ref": r.from_ref.value,
                            "new_path": r.new_path,
                            "similarity": r.similarity,
                        }
                        for r in manifest.renames
                    ],
                )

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

    async def set_manual_tags(
        self, manifest_id: ManifestId, tags: Mapping[str, tuple[ManualTag, ...]]
    ) -> Mapping[str, tuple[str, ...]]:
        """Read the entries that have or get manual tags, write those that change; one transaction.

        Entries without manual tags before or after are not read: on a large version only the
        few tagged ones cost anything.

        Args:
            manifest_id: The manifest.
            tags: The manual tags of each path; a path left out gets none.

        Returns:
            The tags of each entry touched, by path.
        """
        entries = manifest_entries.c
        query = select(manifest_entries).where(
            entries.manifest_id == manifest_id,
            or_(entries.manual_tags != "[]", entries.path.in_(list(tags))),
        )
        touched: dict[str, tuple[str, ...]] = {}
        async with self._write() as connection:
            for row in (await connection.execute(query)).all():
                before = as_entry(row)
                after = replace(before, manual_tags=tags.get(before.path, ()))
                touched[after.path] = after.all_tags
                if after != before:
                    await connection.execute(
                        update(manifest_entries)
                        .where(entries.manifest_id == manifest_id, entries.path == after.path)
                        .values(**tag_columns(after))
                    )
        return touched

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

    async def list_entries(
        self,
        manifest_id: ManifestId,
        *,
        prefix: str,
        tags: TagSelection,
        after: str | None,
        limit: int,
    ) -> Sequence[ManifestEntry]:
        """Return up to ``limit`` entries inside ``prefix`` sorted by path, after the path.

        Args:
            manifest_id: The manifest.
            prefix: Only paths inside this directory; empty: every path.
            tags: Only entries that pass this filter.
            after: Only paths after this one; ``None`` from the start.
            limit: The most entries returned.

        Returns:
            The entries, sorted by path.
        """
        query = select(manifest_entries).where(manifest_entries.c.manifest_id == manifest_id)
        path = manifest_entries.c.path
        if prefix:
            # Range scan on the primary key, no LIKE: "guide/" <= path < "guide0" ('0' follows '/').
            query = query.where(
                or_(path == prefix, and_(path >= f"{prefix}/", path < f"{prefix}0"))
            )
        if tags.tags:
            query = query.where(tag_condition(tags, tag_dialect(self.engine.dialect.name)))
        if after is not None:
            query = query.where(path > after)
        async with self.engine.connect() as connection:
            rows = (await connection.execute(query.order_by(path).limit(limit))).all()
        return tuple(as_entry(row) for row in rows)

    async def list_paths(self, manifest_id: ManifestId, *, limit: int) -> Sequence[str]:
        """Return up to ``limit`` article paths of the manifest, sorted.

        Args:
            manifest_id: The manifest.
            limit: The most paths returned.

        Returns:
            The paths, sorted.
        """
        query = (
            select(manifest_entries.c.path)
            .where(manifest_entries.c.manifest_id == manifest_id)
            .order_by(manifest_entries.c.path)
            .limit(limit)
        )
        async with self.engine.connect() as connection:
            return tuple((await connection.execute(query)).scalars())

    async def count_tags(self, manifest_id: ManifestId, *, limit: int) -> Sequence[tuple[str, int]]:
        """Return up to ``limit`` ``(tag, article count)`` pairs, most used first, then by name.

        Args:
            manifest_id: The manifest.
            limit: The most tags returned.

        Returns:
            The tags with their article counts.
        """
        # ponytail: scans the manifest's entries; add a tag side table with the one planned for
        # the tag filter (see `tag_condition`) when versions are large enough to notice.
        query = _count_tags[self.engine.dialect.name]
        async with self.engine.connect() as connection:
            rows = await connection.execute(query, {"manifest_id": manifest_id, "limit": limit})
            return tuple((row.name, row.n) for row in rows)

    async def get_article(
        self, library_id: LibraryId, ref: VersionRef, path: str
    ) -> StoredArticle | None:
        """Return one article of the version's active manifest, or ``None``.

        Args:
            library_id: The library.
            ref: The exact ref.
            path: The article's path.

        Returns:
            The article with its text, or ``None``.
        """
        query = (
            select(
                manifests.c.id, manifests.c.commit_sha, manifest_entries, article_contents.c.content
            )
            .select_from(
                manifests.join(
                    manifest_entries, manifest_entries.c.manifest_id == manifests.c.id
                ).join(
                    article_contents,
                    and_(
                        article_contents.c.blob_sha == manifest_entries.c.blob_sha,
                        article_contents.c.content_version == manifest_entries.c.content_version,
                    ),
                )
            )
            .where(
                manifests.c.library_id == library_id.value,
                manifests.c.ref == ref.value,
                manifests.c.state == ManifestState.ACTIVE.value,
                manifest_entries.c.path == path,
            )
        )
        async with self.engine.connect() as connection:
            row = (await connection.execute(query)).first()
        if row is None:
            return None
        return StoredArticle(
            manifest_id=ManifestId(row.id),
            commit_sha=row.commit_sha,
            entry=as_entry(row),
            content=row.content,
        )

    async def get_image(
        self, library_id: LibraryId, ref: VersionRef, path: str, *, with_data: bool = True
    ) -> StoredImage | None:
        """Return the image at ``path`` of the version's active manifest, or ``None``.

        Args:
            library_id: The library.
            ref: The exact ref.
            path: The image's path.
            with_data: Whether to read the bytes.

        Returns:
            The image, or ``None``.
        """
        joined = manifests.join(manifest_images, manifest_images.c.manifest_id == manifests.c.id)
        query = (
            select(
                image_blobs.c.blob_sha,
                image_blobs.c.content_type,
                image_blobs.c.data if with_data else literal(b"").label("data"),
            )
            .select_from(
                joined.join(image_blobs, image_blobs.c.blob_sha == manifest_images.c.blob_sha)
            )
            .where(
                manifests.c.library_id == library_id.value,
                manifests.c.ref == ref.value,
                manifests.c.state == ManifestState.ACTIVE.value,
                manifest_images.c.path == path,
            )
        )
        async with self.engine.connect() as connection:
            row = (await connection.execute(query)).first()
        if row is None:
            return None
        return StoredImage(blob_sha=row.blob_sha, content_type=row.content_type, data=row.data)

    async def activate(self, manifest_id: ManifestId, *, at: datetime) -> Version:
        """Make a pending manifest the version's active one, in one transaction.

        Args:
            manifest_id: The manifest.
            at: When it is activated: the version's new ``imported_at``.

        Returns:
            The version as it is now.

        Raises:
            ManifestNotFoundError: No manifest has this ID.
            ManifestNotPendingError: The manifest was superseded.
            ManifestOutdatedError: A newer manifest of the version is active.
        """
        async with self._write() as connection:
            row = (
                await connection.execute(select(manifests).where(manifests.c.id == manifest_id))
            ).first()
            if row is None:
                raise ManifestNotFoundError(manifest_id)
            if row.state == ManifestState.ACTIVE.value:  # a replay: already done
                return await stored_version(connection, row)
            if row.state != ManifestState.PENDING.value:
                raise ManifestNotPendingError(manifest_id, ManifestState(row.state))
            same_version = (
                manifests.c.library_id == row.library_id,
                manifests.c.ref == row.ref,
                manifests.c.state == ManifestState.ACTIVE.value,
            )
            newer = await connection.execute(
                select(manifests.c.id).where(*same_version, manifests.c.created_at > row.created_at)
            )
            if newer.first() is not None:
                raise ManifestOutdatedError(manifest_id)
            # The previous one first: at most one manifest per version may be active.
            await connection.execute(
                update(manifests)
                .where(*same_version)
                .values(state=ManifestState.SUPERSEDED.value, superseded_at=iso(at))
            )
            await connection.execute(
                update(manifests)
                .where(manifests.c.id == manifest_id)
                .values(state=ManifestState.ACTIVE.value)
            )
            moved = {"kind": row.kind, "commit_sha": row.commit_sha, "imported_at": at.isoformat()}
            await connection.execute(
                conflict_insert(connection, library_versions)
                .values(library_id=row.library_id, ref=row.ref, origin=row.origin, **moved)
                .on_conflict_do_update(  # the origin stays the one the version was created with
                    index_elements=[library_versions.c.library_id, library_versions.c.ref],
                    set_=moved,
                )
            )
            return await stored_version(connection, row)

    async def discard_pending(
        self,
        *,
        manifest_id: ManifestId | None,
        library_id: LibraryId | None,
        created_before: datetime | None,
    ) -> int:
        """Delete the pending manifests that match every given filter.

        Args:
            manifest_id: Only this manifest; ``None``: any.
            library_id: Only manifests of this library; ``None``: any.
            created_before: Only manifests stored before this time; ``None``: any.

        Returns:
            How many manifests were deleted.
        """
        doomed = delete(manifests).where(manifests.c.state == ManifestState.PENDING.value)
        if manifest_id is not None:
            doomed = doomed.where(manifests.c.id == manifest_id)
        if library_id is not None:
            doomed = doomed.where(manifests.c.library_id == library_id.value)
        if created_before is not None:
            doomed = doomed.where(manifests.c.created_at < iso(created_before))
        async with self._write() as connection:
            return (await connection.execute(doomed)).rowcount

    async def collect_garbage(self, *, superseded_before: datetime) -> GarbageCollected:
        """Delete manifests superseded before the cutoff, then texts and images no manifest uses.

        Args:
            superseded_before: The cutoff.

        Returns:
            How many manifests, texts and images were deleted.
        """
        async with self._write() as connection:
            old = await connection.execute(
                delete(manifests).where(
                    manifests.c.state == ManifestState.SUPERSEDED.value,
                    manifests.c.superseded_at < iso(superseded_before),
                )
            )
            unused = await connection.execute(
                delete(article_contents).where(
                    ~exists().where(
                        manifest_entries.c.blob_sha == article_contents.c.blob_sha,
                        manifest_entries.c.content_version == article_contents.c.content_version,
                    )
                )
            )
            loose = await connection.execute(
                delete(image_blobs).where(
                    ~exists().where(manifest_images.c.blob_sha == image_blobs.c.blob_sha)
                )
            )
        return GarbageCollected(
            manifests=old.rowcount, contents=unused.rowcount, images=loose.rowcount
        )

    async def remove_version(self, library_id: LibraryId, ref: VersionRef) -> Sequence[ManifestId]:
        """Delete the version row and the manifests of the ref (their entries cascade).

        Args:
            library_id: The library.
            ref: The exact ref.

        Returns:
            The deleted manifest IDs.

        Raises:
            VersionNotFoundError: The library has no such version.
        """
        async with self._write() as connection:
            version = (
                library_versions.c.library_id == library_id.value,
                library_versions.c.ref == ref.value,
            )
            gone = await connection.execute(delete(library_versions).where(*version))
            if gone.rowcount == 0:
                raise VersionNotFoundError(str(library_id), str(ref))
            await connection.execute(
                update(libraries)
                .where(libraries.c.id == library_id.value, libraries.c.pinned_version == ref.value)
                .values(pinned_version=None)
            )
            ids = await connection.execute(
                delete(manifests)
                .where(manifests.c.library_id == library_id.value, manifests.c.ref == ref.value)
                .returning(manifests.c.id)
            )
            return [ManifestId(row.id) for row in ids]

    async def remove_library(self, library_id: LibraryId) -> Sequence[ManifestId]:
        """Delete the library; its versions, manifests and entries cascade.

        Args:
            library_id: The library.

        Returns:
            The deleted manifest IDs.

        Raises:
            LibraryNotFoundError: The library is not in the catalog.
        """
        async with self._write() as connection:
            ids = [
                ManifestId(row.id)
                for row in await connection.execute(
                    select(manifests.c.id).where(manifests.c.library_id == library_id.value)
                )
            ]
            gone = await connection.execute(
                delete(libraries).where(libraries.c.id == library_id.value)
            )
            if gone.rowcount == 0:
                raise LibraryNotFoundError(str(library_id))
            return ids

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


@dataclass(frozen=True, slots=True, kw_only=True)
class SqliteEntrySearch:
    """Implements ``ports.driven.EntrySearch`` with SQLAlchemy Core on SQLite or PostgreSQL."""

    engine: AsyncEngine
    """The database holding the catalog's tables."""

    def _filtered(
        self, manifest_id: ManifestId, prefix: str, tags: TagSelection, text: str | None
    ) -> Select[Any]:
        """Build the query for a manifest's entries that pass the directory, tag and text filters.

        Args:
            manifest_id: The manifest.
            prefix: Only paths inside this directory; empty: every path.
            tags: Only entries that pass this filter.
            text: Only entries whose path or title contains this text, any case.

        Returns:
            The query, selecting whole entries, without order or limit.
        """
        query = select(manifest_entries).where(manifest_entries.c.manifest_id == manifest_id)
        path = manifest_entries.c.path
        if prefix:
            query = query.where(
                or_(path == prefix, and_(path >= f"{prefix}/", path < f"{prefix}0"))
            )
        if tags.tags:
            query = query.where(tag_condition(tags, tag_dialect(self.engine.dialect.name)))
        if text:
            pattern = like_pattern(text)
            query = query.where(
                or_(
                    func.lower(path).like(pattern, escape="\\"),
                    func.lower(manifest_entries.c.title).like(pattern, escape="\\"),
                )
            )
        return query

    async def search(
        self,
        manifest_id: ManifestId,
        *,
        prefix: str,
        tags: TagSelection,
        text: str | None,
        sort: Sort,
        after: tuple[SortValue, str] | None,
        limit: int,
        offset: int = 0,
    ) -> Sequence[ManifestEntry]:
        """Return up to ``limit`` filtered entries in ``sort`` order, after the ``after`` key.

        A keyset query: ``(sort value, path)`` compares as a row, in the sort's direction.
        Titles sort lower-cased and, on PostgreSQL, by code point, as Python compares str. An
        offset is the database's ``OFFSET`` over the same order.

        Args:
            manifest_id: The manifest.
            prefix: Only paths inside this directory; empty: every path.
            tags: Only entries that pass this filter.
            text: Only entries whose path or title contains this text, any case.
            sort: The order.
            after: The sort value and path of the last entry of the previous page.
            limit: The most entries returned.
            offset: How many of the entries in order (after ``after``) to skip first.

        Returns:
            The entries in order.
        """
        path = manifest_entries.c.path
        column: Any = {
            "path": path,
            "title": func.lower(manifest_entries.c.title),
            "size": manifest_entries.c.size,
        }[sort.field]
        if sort.field == "title" and self.engine.dialect.name == "postgresql":
            column = column.collate("C")
        query = self._filtered(manifest_id, prefix, tags, text)
        if after is not None:
            row = tuple_(column, path)
            bound = tuple_(*after)
            query = query.where(row < bound if sort.descending else row > bound)
        order = (column.desc(), path.desc()) if sort.descending else (column, path)
        query = query.order_by(*order).limit(limit)
        if offset:
            query = query.offset(offset)
        async with self.engine.connect() as connection:
            rows = (await connection.execute(query)).all()
        return tuple(as_entry(row) for row in rows)

    async def count(
        self, manifest_id: ManifestId, *, prefix: str, tags: TagSelection, text: str | None
    ) -> int:
        """Count the entries that ``search`` pages over.

        Args:
            manifest_id: The manifest.
            prefix: Only paths inside this directory; empty: every path.
            tags: Only entries that pass this filter.
            text: Only entries whose path or title contains this text, any case.

        Returns:
            How many entries match.
        """
        query = select(func.count()).select_from(
            self._filtered(manifest_id, prefix, tags, text).subquery()
        )
        async with self.engine.connect() as connection:
            return (await connection.execute(query)).scalar_one()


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


@dataclass(frozen=True, slots=True, kw_only=True)
class SqliteArticleCounts:
    """Implements ``ports.driven.ArticleCounts`` with grouped counts of the manifest entries."""

    engine: AsyncEngine
    """The SQLite or PostgreSQL engine."""

    async def count_articles(
        self, versions: Sequence[tuple[LibraryId, VersionRef]]
    ) -> Mapping[tuple[LibraryId, VersionRef], int]:
        """Count the entries of these versions' active manifests: one query per 400 versions.

        Args:
            versions: The versions, as ``(library, ref)``.

        Returns:
            The number of entries of each version's active manifest.
        """
        found: dict[tuple[LibraryId, VersionRef], int] = {}
        async with self.engine.connect() as connection:
            for start in range(0, len(versions), 400):  # two bound variables per version
                batch = [(lib.value, ref.value) for lib, ref in versions[start : start + 400]]
                rows = await connection.execute(
                    select(manifests.c.library_id, manifests.c.ref, func.count())
                    .select_from(
                        manifests.join(
                            manifest_entries, manifest_entries.c.manifest_id == manifests.c.id
                        )
                    )
                    .where(
                        tuple_(manifests.c.library_id, manifests.c.ref).in_(batch),
                        manifests.c.state == ManifestState.ACTIVE.value,
                    )
                    .group_by(manifests.c.library_id, manifests.c.ref)
                )
                for library, ref, count in rows:
                    found[LibraryId(library), VersionRef(ref)] = count
        return found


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


@dataclass(frozen=True, slots=True, kw_only=True)
class SqliteInstructionFiles:
    """Implements ``ports.driven.InstructionFileReader`` on ``catalog_manifest_instructions``."""

    engine: AsyncEngine
    """The database."""

    async def list_instructions(self, manifest_id: ManifestId) -> Sequence[ManifestInstruction]:
        """Return the instruction files kept with the manifest, sorted by path.

        Args:
            manifest_id: The manifest (any state).

        Returns:
            Its files; none for an unknown manifest.
        """
        async with self.engine.connect() as connection:
            rows = await connection.execute(
                select(manifest_instructions.c.path, manifest_instructions.c.content)
                .where(manifest_instructions.c.manifest_id == manifest_id)
                .order_by(manifest_instructions.c.path)
            )
            return tuple(ManifestInstruction(path=r.path, content=r.content) for r in rows)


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


@dataclass(frozen=True, slots=True, kw_only=True)
class SqliteManifestCopier:
    """Implements ``ports.driven.ManifestCopier`` on the catalog's SQLite tables."""

    engine: AsyncEngine
    """The database holding the catalog's tables (SQLite or PostgreSQL)."""

    async def copy_active(
        self,
        library_id: LibraryId,
        ref: VersionRef,
        new_id: ManifestId,
        *,
        at: datetime,
        content_version: int,
    ) -> tuple[Manifest, Sequence[StoredArticle]] | None:
        """Copy the rows of the active manifest with ``INSERT ... SELECT``; one transaction.

        Args:
            library_id: The library.
            ref: The exact ref.
            new_id: The copy's ID.
            at: The copy's creation time.
            content_version: The parser version the texts must be stored by.

        Returns:
            The copy and its articles, or ``None``.

        Raises:
            StoredContentOutdatedError: An entry was stored by another parser version.
        """
        # BEGIN IMMEDIATE, as in ``SqliteManifestRepository._write``: it reads, then writes.
        async with self.engine.execution_options(begin_immediate=True).begin() as connection:
            row = (
                await connection.execute(
                    select(manifests).where(
                        manifests.c.library_id == library_id.value,
                        manifests.c.ref == ref.value,
                        manifests.c.state == ManifestState.ACTIVE.value,
                    )
                )
            ).first()
            if row is None:
                return None
            outdated = await connection.execute(
                select(literal(1)).where(
                    manifest_entries.c.manifest_id == row.id,
                    manifest_entries.c.content_version != content_version,
                )
            )
            if outdated.first() is not None:
                raise StoredContentOutdatedError(str(library_id), str(ref))
            await connection.execute(
                insert(manifests).values(
                    id=new_id,
                    library_id=row.library_id,
                    ref=row.ref,
                    kind=row.kind,
                    commit_sha=row.commit_sha,
                    state=ManifestState.PENDING.value,
                    created_at=iso(at),
                    origin=row.origin,
                    renamed_from=row.renamed_from,
                )
            )
            for table in (
                manifest_entries,
                manifest_images,
                manifest_renames,
                manifest_instructions,
            ):
                columns = [c for c in table.c if c.name != "manifest_id"]
                await connection.execute(
                    insert(table).from_select(
                        ["manifest_id", *(c.name for c in columns)],
                        select(literal(new_id), *columns).where(table.c.manifest_id == row.id),
                    )
                )
            rows = await connection.execute(
                select(manifest_entries, article_contents.c.content)
                .select_from(
                    manifest_entries.join(
                        article_contents,
                        and_(
                            article_contents.c.blob_sha == manifest_entries.c.blob_sha,
                            article_contents.c.content_version
                            == manifest_entries.c.content_version,
                        ),
                    )
                )
                .where(manifest_entries.c.manifest_id == new_id)
                .order_by(manifest_entries.c.path)
            )
            articles = tuple(
                StoredArticle(
                    manifest_id=new_id,
                    commit_sha=row.commit_sha,
                    entry=as_entry(r),
                    content=r.content,
                )
                for r in rows
            )
        copy = replace(
            as_manifest(row),
            id=new_id,
            created_at=at,
            state=ManifestState.PENDING,
            superseded_at=None,
        )
        return copy, articles
