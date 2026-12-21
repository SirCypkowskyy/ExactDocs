"""Name a version's active manifest."""

from dataclasses import dataclass

from exactdocs.catalog.dtos import ActiveManifest, GetActiveManifestQuery
from exactdocs.catalog.models import LibraryId, VersionRef
from exactdocs.catalog.ports.driven import LibraryRepository, ManifestRepository
from exactdocs.catalog.use_cases._lookups import find_version


@dataclass(frozen=True, slots=True, kw_only=True)
class GetActiveManifestUseCase:
    """Implements ``ports.driving.GetActiveManifest``."""

    repository: LibraryRepository
    """Stores the libraries, their versions, settings and manual tags."""
    manifests: ManifestRepository
    """Stores the manifests with their articles, images and renames."""

    async def __call__(self, query: GetActiveManifestQuery) -> ActiveManifest:
        """Name the version's active manifest; unknown library or version raise not-found.

        Args:
            query: The version.

        Returns:
            The version's commit and its active manifest, if any.
        """
        ref = VersionRef(query.ref) if query.ref else None
        library, version = await find_version(self.repository, LibraryId(query.library), ref)
        manifest = await self.manifests.get_active(library.id, version.ref)
        return ActiveManifest(
            library=str(library.id),
            ref=str(version.ref),
            commit_sha=version.commit_sha if manifest is None else manifest.commit_sha,
            manifest_id=None if manifest is None else manifest.id,
        )
