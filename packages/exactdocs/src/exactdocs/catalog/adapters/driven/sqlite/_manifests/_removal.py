"""``ManifestRemoval``: removing pending, superseded, a version's or a library's manifests."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import delete, exists, select, update

from exactdocs.catalog.adapters.driven.sqlite._manifests._renames import ManifestRenames
from exactdocs.catalog.adapters.driven.sqlite._rows import iso
from exactdocs.catalog.adapters.driven.sqlite._tables import (
    article_contents,
    image_blobs,
    libraries,
    library_versions,
    manifest_entries,
    manifest_images,
    manifests,
)
from exactdocs.catalog.errors import LibraryNotFoundError, VersionNotFoundError
from exactdocs.catalog.kinds import ManifestState
from exactdocs.catalog.models import GarbageCollected, LibraryId, ManifestId, VersionRef


@dataclass(frozen=True, slots=True, kw_only=True)
class ManifestRemoval(ManifestRenames):
    """What removes manifests: pending ones, superseded ones, a version's or a library's."""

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
