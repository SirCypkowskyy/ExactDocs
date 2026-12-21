"""List a page of a library's versions."""

from dataclasses import dataclass
from datetime import UTC

from exactdocs.catalog.constants import VERSION_SORT_FIELDS
from exactdocs.catalog.dtos import ListedVersion, ListVersionsQuery, VersionList
from exactdocs.catalog.errors import LibraryNotFoundError
from exactdocs.catalog.models import Access, LibraryId
from exactdocs.catalog.ports.driven import AccessPolicy, ArticleCounts, LibraryRepository
from exactdocs.catalog.use_cases._lookups import require
from exactdocs_kernel import parse_sort, sorted_page


@dataclass(frozen=True, slots=True, kw_only=True)
class ListVersionsUseCase:
    """Implements ``ports.driving.ListVersions``."""

    repository: LibraryRepository
    """Stores the libraries, their versions, settings and manual tags."""
    articles: ArticleCounts
    """Counts the articles of the page's versions, in one query."""
    access: AccessPolicy
    """Decides what the caller may do with the library."""

    async def __call__(self, query: ListVersionsQuery) -> VersionList:
        """List a page of a library's versions, filtered and sorted.

        Args:
            query: The library, the filters, the sort and the page.

        Returns:
            The page, the next cursor and the count of every match. Each version carries its
            article count; its chunk counts are the search index's, which the caller adds.

        Raises:
            LibraryNotFoundError: The library is not in the catalog.
        """
        await require(self.access, query.id, Access.READ)
        sort = parse_sort(query.sort, allowed=VERSION_SORT_FIELDS, default="ref")
        library = await self.repository.get(LibraryId(query.id))
        if library is None:
            raise LibraryNotFoundError(query.id)
        default = library.default_version()
        needle = query.q.lower() if query.q else None
        kinds, origins = set(query.kind or ()), set(query.origin or ())
        found = [
            v
            for v in library.versions
            if (needle is None or needle in str(v.ref).lower() or needle in v.commit_sha.lower())
            and (not kinds or v.kind in kinds)
            and (not origins or v.origin in origins)
            and (query.imported_after is None or v.imported_at >= query.imported_after)
            and (query.imported_before is None or v.imported_at < query.imported_before)
        ]
        page = sorted_page(
            found,
            sort=sort,
            key_field="ref",
            values={
                "ref": lambda v: str(v.ref),
                "kind": lambda v: v.kind.value,
                "imported_at": lambda v: v.imported_at.astimezone(UTC).isoformat(),
                "origin": lambda v: v.origin.value,
            },
            key=lambda v: str(v.ref),
            limit=query.limit,
            cursor=query.cursor,
            offset=query.offset,
        )
        counts = (
            await self.articles.count_articles([(library.id, v.ref) for v in page.items])
            if page.items
            else {}
        )
        return VersionList(
            library=str(library.id),
            versions=[
                ListedVersion.listed(
                    v, is_default=v == default, articles=counts.get((library.id, v.ref), 0)
                )
                for v in page.items
            ],
            next_cursor=page.next_cursor,
            total=len(found),
        )
