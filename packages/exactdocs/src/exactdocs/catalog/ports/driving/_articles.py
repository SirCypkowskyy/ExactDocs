"""What other domains ask about a manifest's articles: their text, tags and renames."""

from typing import Protocol

from exactdocs.catalog.dtos import (
    ApplyManualTagsCommand,
    ArticleTitles,
    FindStoredArticlesQuery,
    GetArticleTitlesQuery,
    GetInstructionFilesQuery,
    GetVersionTagsQuery,
    InstructionFiles,
    ListRenamesQuery,
    ManualTagsOut,
    RenameList,
    RenamesReplaced,
    ReplaceRenamesCommand,
    RetaggedManifest,
    SetImportedTagsCommand,
    SetManualTagsCommand,
    StoredArticles,
    VersionTags,
)


class ListRenames(Protocol):
    """List every rename stored with a version (same errors as ``ResolveRenamedPath``)."""

    async def __call__(self, query: ListRenamesQuery) -> RenameList:
        """Run the use case.

        Args:
            query: The version.

        Returns:
            Its renames, by old path.
        """
        ...


class GetArticleTitles(Protocol):
    """Name the titles of some articles of a manifest, for domains that hold its ID (one query)."""

    async def __call__(self, query: GetArticleTitlesQuery) -> ArticleTitles:
        """Run the use case.

        Args:
            query: The manifest and the paths.

        Returns:
            The titles found.
        """
        ...


class GetInstructionFiles(Protocol):
    """Read the instruction files kept with a manifest, for domains that hold its ID (RET-08)."""

    async def __call__(self, query: GetInstructionFilesQuery) -> InstructionFiles:
        """Run the use case.

        Args:
            query: The manifest.

        Returns:
            Its instruction files, sorted by path.
        """
        ...


class SetManualTags(Protocol):
    """Set the tags a user gives an article path by hand, for every version of the library.

    They replace the path's earlier manual tags (none forgets them) and combine with the imported
    tags of every article at that path, and of every article a rename map traces back to it, in
    the versions imported so far. Listings and tag counts see them at once; the answer names
    the articles whose tags changed, for the copies other domains keep.

    Raises ``LibraryNotFoundError``, and a validation error for a malformed path or a value that
    cannot be a tag.
    """

    async def __call__(self, command: SetManualTagsCommand) -> ManualTagsOut:
        """Run the use case.

        Args:
            command: The library, the path and its tags.

        Returns:
            The path's tags and the manifests whose articles were re-tagged.
        """
        ...


class ApplyManualTags(Protocol):
    """Give a manifest the manual tags its library has now (before it is activated).

    Returns the articles that carry manual tags, or carried some, with their tags now. Raises
    ``ManifestNotFoundError``.
    """

    async def __call__(self, command: ApplyManualTagsCommand) -> RetaggedManifest:
        """Run the use case.

        Args:
            command: The manifest.

        Returns:
            Its articles whose tags changed.
        """
        ...


class ReplaceRenames(Protocol):
    """Replace the rename map of a version's active manifest and re-tag from the new map.

    Every pending and active manifest of the library is re-tagged: a map is followed by the
    versions after it as well. Returns, per manifest, the articles that carry manual tags or
    carried some, with their tags now. Raises ``LibraryNotFoundError`` and
    ``VersionNotFoundError`` (also when the version has no active manifest).
    """

    async def __call__(self, command: ReplaceRenamesCommand) -> RenamesReplaced:
        """Run the use case.

        Args:
            command: The version and its new rename map.

        Returns:
            The manifest and every manifest re-tagged.
        """
        ...


class GetVersionTags(Protocol):
    """Name a version's active manifest with each article's path, front matter and imported tags.

    For the importer, which derives imported tags again when tag rules change. The ref must
    match exactly. Raises ``LibraryNotFoundError`` / ``VersionNotFoundError``.
    """

    async def __call__(self, query: GetVersionTagsQuery) -> VersionTags:
        """Run the use case.

        Args:
            query: The library and the exact ref.

        Returns:
            The active manifest and each article's tag sources; none while it has no manifest.
        """
        ...


class SetImportedTags(Protocol):
    """Replace the imported tags of articles of a manifest in one transaction (manual ones stay).

    Returns every given article the manifest has, changed or not, with every tag it carries
    now, so the copies other domains keep can always be brought in line. Raises
    ``ManifestNotFoundError``.
    """

    async def __call__(self, command: SetImportedTagsCommand) -> RetaggedManifest:
        """Run the use case.

        Args:
            command: The manifest and the new imported tags of some of its articles.

        Returns:
            Those articles with every tag they now carry.
        """
        ...


class FindStoredArticles(Protocol):
    """Return what the library's manifests hold for these files: same path, blob and version.

    For the importer: a file whose path, git blob SHA and content version (the parser version)
    are stored already is not parsed again. Any manifest of the library counts, whatever its
    state. An unknown library holds nothing (no error).
    """

    async def __call__(self, query: FindStoredArticlesQuery) -> StoredArticles:
        """Run the use case.

        Args:
            query: The library, the version imported, the parser version and the files.

        Returns:
            What is stored for the files found.
        """
        ...
