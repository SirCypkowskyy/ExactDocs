"""What people and agents ask when they browse libraries: the ports the HTTP API and MCP serve."""

from typing import Protocol

from exactdocs.catalog.dtos import (
    Article,
    ArticleList,
    Asset,
    GetArticleQuery,
    GetAssetQuery,
    GetLibraryQuery,
    GetLogoQuery,
    LibraryDetail,
    LibraryList,
    ListArticlesQuery,
    ListLibrariesQuery,
    ListTagsQuery,
    ListVersionsQuery,
    Logo,
    PinDefaultVersionCommand,
    RenamedPath,
    ResolvedVersion,
    ResolveRenamedPathQuery,
    ResolveVersionQuery,
    TagList,
    UpdateLibraryCommand,
    VersionList,
)


class ListLibraries(Protocol):
    """List a page of libraries and their indexed versions."""

    async def __call__(
        self,
        query: ListLibrariesQuery,
        *,
        only: frozenset[str] | None = None,
        without: frozenset[str] = frozenset(),
    ) -> LibraryList:
        """Run the use case.

        Args:
            query: The page size and the cursor of the previous page.
            only: Case-folded library IDs; when given, no other library is listed.
            without: Case-folded library IDs that are not listed.

        Returns:
            The page of libraries, sorted by ID, with the next cursor.
        """
        ...


class GetLibrary(Protocol):
    """Fetch one library; raises ``LibraryNotFoundError`` when it is missing."""

    async def __call__(self, query: GetLibraryQuery) -> LibraryDetail:
        """Run the use case.

        Args:
            query: The library ID.

        Returns:
            The library with every version and its settings.
        """
        ...


class ResolveVersion(Protocol):
    """Resolve a context7-style ID to the one version it names.

    Raises ``LibraryNotFoundError`` / ``VersionNotFoundError`` (naming the library's versions)
    for unknown targets and a validation error for a malformed ID or an ambiguous short SHA. Never
    falls back to another version; a ref that differs from an imported one only by a leading ``v``
    is that version, with a note (#605).
    """

    async def __call__(self, query: ResolveVersionQuery) -> ResolvedVersion:
        """Run the use case.

        Args:
            query: `/owner/repo` or `/owner/repo/<ref>`.

        Returns:
            The version it names, with its library.
        """
        ...


class ListVersions(Protocol):
    """List the versions of a library, filtered, sorted and paged."""

    async def __call__(self, query: ListVersionsQuery) -> VersionList:
        """Run the use case.

        Args:
            query: The library, the filters, the sort and the page.

        Returns:
            The page of versions, with the next cursor and the total.
        """
        ...


class ListArticles(Protocol):
    """List the articles of a version (default version without a ref), sorted by path.

    A ref that differs from an imported one only by a leading ``v`` is that version, with a note
    (#605). Raises ``VersionNotFoundError`` for a ref that names no version (naming the library's
    versions) and ``ArticleNotFoundError`` when the version has no active manifest.
    """

    async def __call__(self, query: ListArticlesQuery) -> ArticleList:
        """Run the use case.

        Args:
            query: The version, the filters and the page.

        Returns:
            The page of articles, sorted by path, with the next cursor.
        """
        ...


class ListTags(Protocol):
    """Count the tags of a version's articles (default version without a ref), most used first.

    A ref is read as ``ListArticles`` reads it (#605). Raises ``ArticleNotFoundError`` when the
    version has no active manifest.
    """

    async def __call__(self, query: ListTagsQuery) -> TagList:
        """Run the use case.

        Args:
            query: The version.

        Returns:
            Its most used tags, with their counts.
        """
        ...


class ResolveRenamedPath(Protocol):
    """Follow a path across the renames git detected when the version was imported.

    With ``from_ref``: where is ``path`` of ``from_ref`` in ``ref``? Each version names the one
    it follows (its map was detected against it), and the maps of every version between the
    two are followed hop by hop, whichever was imported first. Versions with no such link
    between them (another branch, a version removed in between) give ``None``.

    Without it, one hop. ``FORWARD``: where did ``path`` of the previous version go in ``ref``?
    ``BACK``: where was ``path`` of ``ref`` in the previous version? ``None`` when the version's
    manifest has no such rename (or none were detected). A tag's map covers the previous
    numeric tag. A branch's map builds up over its syncs: renames are kept, chained (A to B,
    then B to C gives A to C) and dropped when their target is gone.

    Raises ``LibraryNotFoundError`` / ``VersionNotFoundError`` for an unknown target or
    ``from_ref`` and ``ArticleNotFoundError`` when the version has no active manifest.
    """

    async def __call__(self, query: ResolveRenamedPathQuery) -> RenamedPath | None:
        """Run the use case.

        Args:
            query: The version, the path and the direction.

        Returns:
            The move, or ``None`` when git saw none.
        """
        ...


class GetAsset(Protocol):
    """Read one image of a version (default version without a ref).

    Raises ``LibraryNotFoundError``, ``VersionNotFoundError`` or ``AssetNotFoundError`` (the
    version has no active manifest, or the manifest has no image at that path).
    """

    async def __call__(self, query: GetAssetQuery) -> Asset:
        """Run the use case.

        Args:
            query: The version, the image path and the blob SHAs the caller holds.

        Returns:
            The image, or ``unchanged`` without bytes when the caller holds it.
        """
        ...


class GetLogo(Protocol):
    """Read a library's logo (#504).

    Raises ``LibraryNotFoundError`` (also for a library the caller may not read) or
    ``LogoNotFoundError`` (the importer found none in its default version).
    """

    async def __call__(self, query: GetLogoQuery) -> Logo:
        """Run the use case.

        Args:
            query: The library and the logo versions the caller holds.

        Returns:
            The logo, or ``unchanged`` without bytes when the caller holds it.
        """
        ...


class GetArticle(Protocol):
    """Read one article of a version (default version without a ref).

    A ref is read as ``ListArticles`` reads it (#605). Raises ``ArticleNotFoundError`` when the
    version has no active manifest or no such path.
    """

    async def __call__(self, query: GetArticleQuery) -> Article:
        """Run the use case.

        Args:
            query: The version and the article path.

        Returns:
            The article with its text and metadata.
        """
        ...


class UpdateLibrary(Protocol):
    """Set a library's title and/or description by hand; later README imports keep them.

    Raises ``LibraryNotFoundError``.
    """

    async def __call__(self, command: UpdateLibraryCommand) -> LibraryDetail:
        """Run the use case.

        Args:
            command: The library and the fields to change.

        Returns:
            The library as it is now.
        """
        ...


class PinDefaultVersion(Protocol):
    """Pin the library's default version to an imported one, or unpin it (LIB-10).

    A ref is matched exactly (or as a unique short SHA), never approximated. Raises
    ``LibraryNotFoundError`` / ``VersionNotFoundError``. Unpinned, the default follows the
    default-version rule again. Removing the pinned version unpins the library.
    """

    async def __call__(self, command: PinDefaultVersionCommand) -> LibraryDetail:
        """Run the use case.

        Args:
            command: The library and the ref to pin; no ref unpins.

        Returns:
            The library as it is now.
        """
        ...
