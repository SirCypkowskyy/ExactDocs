"""List a page of the libraries the caller may read."""

from collections.abc import Sequence
from dataclasses import dataclass

from exactdocs.catalog.constants import LIBRARY_SORT_FIELDS
from exactdocs.catalog.dtos import LibraryList, ListLibrariesQuery
from exactdocs.catalog.models import Library
from exactdocs.catalog.ports.driven import AccessPolicy, ArticleCounts, LibraryRepository
from exactdocs.catalog.use_cases._libraries._matching import last_imported, library_matches
from exactdocs_kernel import parse_sort, sorted_page


@dataclass(frozen=True, slots=True, kw_only=True)
class ListLibrariesUseCase:
    """Implements ``ports.driving.ListLibraries``."""

    repository: LibraryRepository
    """Stores the libraries, their versions, settings and manual tags."""
    articles: ArticleCounts
    """Counts the articles of the page's default versions, in one query."""
    access: AccessPolicy
    """Decides what the caller may do with the library."""

    async def __call__(
        self,
        query: ListLibrariesQuery,
        *,
        only: frozenset[str] | None = None,
        without: frozenset[str] = frozenset(),
    ) -> LibraryList:
        """List a page of the libraries the caller may read, filtered and sorted.

        Permissions apply first: a hidden library is in no page and in no count.

        Args:
            query: The filters, the sort, the page size and the cursor of the previous page.
            only: Case-folded library IDs; when given, no other library is listed.
            without: Case-folded library IDs that are not listed. The caller resolves what
                the catalog does not know (the AI switch, say) into these two sets.

        Returns:
            The page of libraries with the next cursor and the count of every match.
        """
        sort = parse_sort(query.sort, allowed=LIBRARY_SORT_FIELDS, default="id")
        every = await self.repository.list_all()
        readable = await self.access.readable([lib.id.value for lib in every])
        libraries = [lib for lib in every if lib.id.value in readable]
        libraries = [
            lib
            for lib in libraries
            if lib.id.value.lower() not in without
            and (only is None or lib.id.value.lower() in only)
        ]
        libraries = [lib for lib in libraries if library_matches(lib, query)]
        # Sorting by articles needs every match's count; otherwise only the page's are asked for.
        counts = await self._article_counts(libraries) if sort.field == "article_count" else {}
        page = sorted_page(
            libraries,
            sort=sort,
            key_field="id",
            values={
                "id": lambda lib: lib.id.value,
                "title": lambda lib: lib.title.lower(),
                "last_imported_at": last_imported,
                "version_count": lambda lib: len(lib.versions),
                "article_count": lambda lib: counts.get(lib.id.value, 0),
            },
            key=lambda lib: lib.id.value,
            limit=query.limit,
            cursor=query.cursor,
            offset=query.offset,
        )
        if sort.field != "article_count":
            counts = await self._article_counts(page.items)
        return LibraryList.from_page(page, article_counts=counts)

    async def _article_counts(self, libraries: Sequence[Library]) -> dict[str, int]:
        """Count the articles of each library's default version, in one query.

        Args:
            libraries: The libraries to count.

        Returns:
            The count by library ID; a library without a default version is left out.
        """
        defaults = [(lib.id, d.ref) for lib in libraries if (d := lib.default_version())]
        counts = await self.articles.count_articles(defaults) if defaults else {}
        return {lib.value: n for (lib, _), n in counts.items()}
