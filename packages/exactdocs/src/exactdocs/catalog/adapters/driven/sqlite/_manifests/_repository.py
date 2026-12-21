"""``SqliteManifestRepository``: storing a manifest, its manual tags, and activating it."""

import json
from collections.abc import Mapping
from dataclasses import dataclass, replace
from datetime import datetime

from sqlalchemy import insert, or_, select, update

from exactdocs.catalog.adapters.driven.sqlite._manifests._removal import ManifestRemoval
from exactdocs.catalog.adapters.driven.sqlite._rows import (
    as_entry,
    conflict_insert,
    iso,
    stored_version,
    tag_columns,
)
from exactdocs.catalog.adapters.driven.sqlite._tables import (
    article_contents,
    image_blobs,
    library_versions,
    manifest_entries,
    manifest_images,
    manifest_instructions,
    manifest_renames,
    manifests,
)
from exactdocs.catalog.errors import (
    ManifestNotFoundError,
    ManifestNotPendingError,
    ManifestOutdatedError,
    VersionNotFoundError,
)
from exactdocs.catalog.kinds import ManifestState
from exactdocs.catalog.models import (
    ContentKey,
    Manifest,
    ManifestId,
    ManualTag,
    StoredImage,
    Version,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class SqliteManifestRepository(ManifestRemoval):
    """Implements ``ports.driven.ManifestRepository`` with SQLAlchemy Core on SQLite."""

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
