"""Count the tags of a version's active manifest."""

from dataclasses import dataclass

from exactdocs.catalog.constants import MAX_TAG_FACETS
from exactdocs.catalog.dtos import ListTagsQuery, TagCount, TagList
from exactdocs.catalog.errors import ArticleNotFoundError
from exactdocs.catalog.models import Access, LibraryId, VersionRef
from exactdocs.catalog.ports.driven import AccessPolicy, LibraryRepository, ManifestRepository
from exactdocs.catalog.use_cases._lookups import read_version, require


@dataclass(frozen=True, slots=True, kw_only=True)
class ListTagsUseCase:
    """Implements ``ports.driving.ListTags``."""

    repository: LibraryRepository
    """Stores the libraries, their versions, settings and manual tags."""
    manifests: ManifestRepository
    """Stores the manifests with their articles, images and renames."""
    access: AccessPolicy
    """Decides what the caller may do with the library."""

    async def __call__(self, query: ListTagsQuery) -> TagList:
        """Count the tags of the version's active manifest.

        Args:
            query: The version.

        Returns:
            Its most used tags, with their counts.

        Raises:
            ArticleNotFoundError: The version has no active manifest.
        """
        await require(self.access, query.library, Access.READ)
        ref = VersionRef(query.ref) if query.ref else None
        library, version, notes = await read_version(self.repository, LibraryId(query.library), ref)
        manifest = await self.manifests.get_active(library.id, version.ref)
        if manifest is None:
            raise ArticleNotFoundError(str(library.id), str(version.ref), None)
        # One more than shown tells whether tags were left out.
        counted = await self.manifests.count_tags(manifest.id, limit=MAX_TAG_FACETS + 1)
        return TagList(
            library=str(library.id),
            ref=str(version.ref),
            commit_sha=manifest.commit_sha,
            tags=[TagCount(tag=tag, count=count) for tag, count in counted[:MAX_TAG_FACETS]],
            truncated=len(counted) > MAX_TAG_FACETS,
            notes=notes,
        )
