"""Read the tags of every entry of a version's active manifest."""

from dataclasses import dataclass

from exactdocs.catalog.constants import TAG_SOURCE_PAGE
from exactdocs.catalog.dtos import ArticleTagSource, GetVersionTagsQuery, VersionTags
from exactdocs.catalog.errors import LibraryNotFoundError, VersionNotFoundError
from exactdocs.catalog.models import LibraryId, TagSelection, VersionRef
from exactdocs.catalog.ports.driven import LibraryRepository, ManifestRepository


@dataclass(frozen=True, slots=True, kw_only=True)
class GetVersionTagsUseCase:
    """Implements ``ports.driving.GetVersionTags``."""

    repository: LibraryRepository
    """Stores the libraries, their versions, settings and manual tags."""
    manifests: ManifestRepository
    """Stores the manifests with their articles, images and renames."""

    async def __call__(self, query: GetVersionTagsQuery) -> VersionTags:
        """Read every entry of the version's active manifest, page by page.

        Args:
            query: The library and the exact ref.

        Returns:
            The active manifest and each article's tag sources; none while it has no manifest.

        Raises:
            LibraryNotFoundError: The library is not in the catalog.
            VersionNotFoundError: The library has no version of exactly this ref.
        """
        library = await self.repository.get(LibraryId(query.library))
        if library is None:
            raise LibraryNotFoundError(query.library)
        version = next((v for v in library.versions if v.ref == VersionRef(query.ref)), None)
        if version is None:
            raise VersionNotFoundError(str(library.id), query.ref)
        manifest = await self.manifests.get_active(library.id, version.ref)
        articles: list[ArticleTagSource] = []
        after: str | None = None
        while manifest is not None:
            page = await self.manifests.list_entries(
                manifest.id, prefix="", tags=TagSelection(), after=after, limit=TAG_SOURCE_PAGE
            )
            articles += [
                ArticleTagSource(path=e.path, front_matter=e.front_matter, tags=list(e.tags))
                for e in page
            ]
            if len(page) < TAG_SOURCE_PAGE:
                break
            after = page[-1].path
        return VersionTags(
            library=str(library.id),
            ref=str(version.ref),
            manifest_id=None if manifest is None else manifest.id,
            articles=articles,
        )
