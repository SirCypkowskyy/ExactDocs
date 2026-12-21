"""Read one image of a version's active manifest."""

from dataclasses import dataclass

from exactdocs.catalog.dtos import Asset, GetAssetQuery
from exactdocs.catalog.errors import AssetNotFoundError
from exactdocs.catalog.models import Access, LibraryId, VersionRef
from exactdocs.catalog.ports.driven import AccessPolicy, LibraryRepository, ManifestRepository
from exactdocs.catalog.use_cases._lookups import read_version, require


@dataclass(frozen=True, slots=True, kw_only=True)
class GetAssetUseCase:
    """Implements ``ports.driving.GetAsset``."""

    repository: LibraryRepository
    """Stores the libraries, their versions, settings and manual tags."""
    manifests: ManifestRepository
    """Stores the manifests with their articles, images and renames."""
    access: AccessPolicy
    """Decides what the caller may do with the library."""

    async def __call__(self, query: GetAssetQuery) -> Asset:
        """Read one image of the version's active manifest.

        Args:
            query: The version, the image path and the blob SHAs the caller holds.

        Returns:
            The image, or ``unchanged`` without bytes when the caller holds it.

        Raises:
            AssetNotFoundError: The version has no image at this path.
        """
        await require(self.access, query.library, Access.READ)
        ref = VersionRef(query.ref) if query.ref else None
        library, version, _ = await read_version(self.repository, LibraryId(query.library), ref)
        known = bool(query.known_blob_shas)
        image = await self.manifests.get_image(
            library.id, version.ref, query.path, with_data=not known
        )
        if image is not None and known and image.blob_sha in query.known_blob_shas:
            return Asset(
                blob_sha=image.blob_sha, content_type=image.content_type, data=b"", unchanged=True
            )
        if image is not None and known:  # a miss: now read the bytes
            image = await self.manifests.get_image(library.id, version.ref, query.path)
        if image is None:
            raise AssetNotFoundError(str(library.id), str(version.ref), query.path)
        return Asset(blob_sha=image.blob_sha, content_type=image.content_type, data=image.data)
