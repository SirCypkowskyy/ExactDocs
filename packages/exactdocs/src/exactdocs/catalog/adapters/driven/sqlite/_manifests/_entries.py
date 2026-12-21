"""``ManifestEntries``: a stored manifest's entries, tags, articles and images."""

from collections.abc import Sequence
from dataclasses import dataclass

from sqlalchemy import and_, literal, or_, select, text

from exactdocs.catalog.adapters.driven.sqlite._manifests._store import ManifestStore
from exactdocs.catalog.adapters.driven.sqlite._rows import as_entry
from exactdocs.catalog.adapters.driven.sqlite._tables import (
    article_contents,
    image_blobs,
    manifest_entries,
    manifest_images,
    manifests,
)
from exactdocs.catalog.adapters.driven.sqlite._tags import tag_condition, tag_dialect
from exactdocs.catalog.kinds import ManifestState
from exactdocs.catalog.models import (
    LibraryId,
    ManifestEntry,
    ManifestId,
    StoredArticle,
    StoredImage,
    TagSelection,
    VersionRef,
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
class ManifestEntries(ManifestStore):
    """The entries, tags, articles and images of a stored manifest."""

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
