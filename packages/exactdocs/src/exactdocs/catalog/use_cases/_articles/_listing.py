"""List a page of a version's articles inside a directory."""

from dataclasses import dataclass

from exactdocs.catalog.constants import ARTICLE_SORT_FIELDS
from exactdocs.catalog.dtos import ArticleList, ArticleSummary, ListArticlesQuery
from exactdocs.catalog.errors import ArticleNotFoundError
from exactdocs.catalog.models import Access, LibraryId, VersionRef
from exactdocs.catalog.ports.driven import (
    AccessPolicy,
    EntrySearch,
    LibraryRepository,
    ManifestRepository,
)
from exactdocs.catalog.use_cases._articles._sort_values import article_sort_field, entry_value
from exactdocs.catalog.use_cases._lookups import read_version, require
from exactdocs_kernel import decode_sort_cursor, encode_sort_cursor, page_offset, parse_sort


@dataclass(frozen=True, slots=True, kw_only=True)
class ListArticlesUseCase:
    """Implements ``ports.driving.ListArticles``."""

    repository: LibraryRepository
    """Stores the libraries, their versions, settings and manual tags."""
    manifests: ManifestRepository
    """Stores the manifests with their articles, images and renames."""
    entries: EntrySearch
    """Filters, sorts and pages a manifest's entries."""
    access: AccessPolicy
    """Decides what the caller may do with the library."""

    async def __call__(self, query: ListArticlesQuery) -> ArticleList:
        """List a page of the active manifest's articles inside a directory, sorted by path.

        The prefix is a directory: ``guide`` matches ``guide`` itself and everything under
        ``guide/``, not ``guide-old/``.

        Args:
            query: The version, the filters and the page.

        Returns:
            The page of articles, sorted by path, with the next cursor.

        Raises:
            ArticleNotFoundError: The version has no active manifest.
        """
        await require(self.access, query.library, Access.READ)
        ref = VersionRef(query.ref) if query.ref else None
        library, version, notes = await read_version(self.repository, LibraryId(query.library), ref)
        manifest = await self.manifests.get_active(library.id, version.ref)
        if manifest is None:
            raise ArticleNotFoundError(str(library.id), str(version.ref), None)
        sort = parse_sort(query.sort, allowed=ARTICLE_SORT_FIELDS, default="path")
        skip = page_offset(cursor=query.cursor, offset=query.offset)
        after = (
            decode_sort_cursor(query.cursor, sort, key_field="path")
            if query.cursor is not None
            else None
        )
        prefix = query.path_prefix.strip("/")
        tags = query.tag_filter.selection()
        entries = await self.entries.search(
            manifest.id,
            prefix=prefix,
            tags=tags,
            text=query.q,
            sort=sort,
            after=after,
            offset=skip,
            limit=query.limit + 1,  # one more than asked tells whether another page follows
        )
        page = entries[: query.limit]
        more = len(entries) > query.limit
        return ArticleList(
            library=str(library.id),
            ref=str(version.ref),
            commit_sha=manifest.commit_sha,
            manifest_id=manifest.id,
            articles=[ArticleSummary.from_model(e) for e in page],
            next_cursor=(
                encode_sort_cursor(
                    sort,
                    key_field="path",
                    value=entry_value(page[-1], article_sort_field(sort)),
                    key=page[-1].path,
                )
                if more
                else None
            ),
            total=await self.entries.count(manifest.id, prefix=prefix, tags=tags, text=query.q),
            notes=notes,
        )
