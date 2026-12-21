"""List the renames stored with a version's active manifest."""

from dataclasses import dataclass

from exactdocs.catalog.constants import MAX_RENAMES
from exactdocs.catalog.dtos import ListRenamesQuery, RenamedPath, RenameList
from exactdocs.catalog.models import Access
from exactdocs.catalog.ports.driven import AccessPolicy, LibraryRepository, ManifestRepository
from exactdocs.catalog.use_cases._lookups import require
from exactdocs.catalog.use_cases._renames._chains import renames_manifest


@dataclass(frozen=True, slots=True, kw_only=True)
class ListRenamesUseCase:
    """Implements ``ports.driving.ListRenames``."""

    repository: LibraryRepository
    """Stores the libraries, their versions, settings and manual tags."""
    manifests: ManifestRepository
    """Stores the manifests with their articles, images and renames."""
    access: AccessPolicy
    """Decides what the caller may do with the library."""

    async def __call__(self, query: ListRenamesQuery) -> RenameList:
        """List the renames stored with the version's active manifest.

        Args:
            query: The version.

        Returns:
            Its renames, by old path.
        """
        await require(self.access, query.library, Access.READ)
        library, ref, manifest = await renames_manifest(
            self.repository, self.manifests, query.library, query.ref
        )
        renames = await self.manifests.list_renames(manifest, limit=MAX_RENAMES)
        return RenameList(renames=[RenamedPath.from_model(library, ref, r) for r in renames])
