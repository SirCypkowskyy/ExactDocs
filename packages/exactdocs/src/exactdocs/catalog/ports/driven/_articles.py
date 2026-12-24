"""What the catalog needs to find, count and re-tag the articles of manifests."""

from collections.abc import Collection, Mapping, Sequence
from typing import Protocol

from exactdocs.catalog.models import (
    ImportedTags,
    LibraryId,
    ManifestEntry,
    ManifestId,
    ManifestInstruction,
    StoredArticle,
    TagSelection,
    VersionRef,
)
from exactdocs_kernel import Sort, SortValue


class ArticleCounts(Protocol):
    """Counts the articles of many versions at once, for the version and library lists.

    A read of the same tables as ``ManifestRepository``, split from it for ``PLR0904``.
    """

    async def count_articles(
        self, versions: Sequence[tuple[LibraryId, VersionRef]]
    ) -> Mapping[tuple[LibraryId, VersionRef], int]:
        """Count the entries of these versions' active manifests, by (library, ref).

        Versions without an active manifest are left out. Batched like
        ``ManifestRepository.get_active_many``: a page of versions costs one query, not one
        per version.

        Args:
            versions: The versions, as ``(library, ref)``.

        Returns:
            The number of entries of each version's active manifest.
        """
        ...


class ImportedTagWriter(Protocol):
    """Rewrites the imported tags of manifest entries (after a library's tag rules changed).

    Split from ``ManifestRepository`` only to keep that port within ruff's public-method limit
    (PLR0904): same tables, same transaction rules. Do not fold it back in.
    """

    async def set_imported_tags(
        self, manifest_id: ManifestId, tags: Mapping[str, ImportedTags]
    ) -> Mapping[str, tuple[str, ...]]:
        """Replace the imported tags of the entries at these paths, in one transaction.

        Only entries whose tags or their sources differ are written; manual tags are kept; paths
        the manifest lacks are ignored. Returns the ``all_tags`` of every given entry the manifest
        has, changed or not, so copies kept elsewhere can be brought in line (also after a crash
        between this write and theirs).

        Args:
            manifest_id: The manifest.
            tags: The new imported tags with their sources, by path.

        Returns:
            The tags of each given entry the manifest has, by path.
        """
        ...


class ArticleTitleFinder(Protocol):
    """Titles of a manifest's articles by path, for other domains (one query per batch)."""

    async def titles(self, manifest_id: ManifestId, paths: Collection[str]) -> Mapping[str, str]:
        """Return the title of each of these paths of the manifest.

        Args:
            manifest_id: The manifest (any state).
            paths: The article paths.

        Returns:
            The titles found; paths the manifest does not have are left out, and an unknown
            manifest has none.
        """
        ...


class StoredArticleFinder(Protocol):
    """Finds stored articles by what they were imported from, across a library's manifests.

    Split from ``ManifestRepository`` only to keep that port within ruff's public-method limit
    (PLR0904), like ``ImportedTagWriter``: same tables.
    """

    async def find_articles(
        self,
        library_id: LibraryId,
        ref: VersionRef | None,
        content_version: int,
        files: Collection[tuple[str, str]],
    ) -> Sequence[StoredArticle]:
        """Return one stored article per ``(path, blob SHA)`` stored with ``content_version``.

        The active manifest of ``ref`` (the version being refreshed) is looked in first, then
        any manifest of the library (pending, active or superseded); files no manifest holds
        that way are left out. Batched and indexed, so a caller may pass thousands of files
        whatever the size of the catalog.

        Args:
            library_id: The library.
            ref: The version being imported, looked in first; ``None``: none.
            content_version: The parser version the texts must be stored by.
            files: The files, as ``(path, blob SHA)``.

        Returns:
            One stored article per file found.
        """
        ...


class InstructionFileReader(Protocol):
    """Reads the instruction files kept with a manifest (RET-08).

    Split from ``ManifestRepository`` for the same reason as ``ImportedTagWriter`` (PLR0904):
    same tables; ``ManifestRepository.add`` stores them, ``ManifestCopier`` copies them.
    """

    async def list_instructions(self, manifest_id: ManifestId) -> Sequence[ManifestInstruction]:
        """Return the instruction files kept with the manifest, sorted by path.

        Args:
            manifest_id: The manifest (any state).

        Returns:
            Its files; none for an unknown manifest.
        """
        ...


class EntrySearch(Protocol):
    """Filters, sorts and pages the entries of a manifest in the store.

    A read of the same tables as ``ManifestRepository``, split from it for ``PLR0904``.
    """

    async def search(
        self,
        manifest_id: ManifestId,
        *,
        prefix: str,
        tags: TagSelection,
        text: str | None,
        sort: Sort,
        after: tuple[SortValue, str] | None,
        limit: int,
        offset: int = 0,
    ) -> Sequence[ManifestEntry]:
        """Return up to ``limit`` filtered entries in ``sort`` order, after the ``after`` key.

        The filters are those of ``ManifestRepository.list_entries`` plus ``text``.
        ``sort.field`` is ``path``, ``title`` (compared lower-cased, by code point) or ``size``;
        the path breaks ties, in the sort's direction.

        Args:
            manifest_id: The manifest.
            prefix: Only paths inside this directory; empty: every path.
            tags: Only entries that pass this filter.
            text: Only entries whose path or title contains this text, any case; ``None``: all.
            sort: The order.
            after: The sort value and path of the last entry of the previous page.
            limit: The most entries returned.
            offset: How many of the entries in order (after ``after``) to skip first.

        Returns:
            The entries in order.
        """
        ...

    async def count(
        self, manifest_id: ManifestId, *, prefix: str, tags: TagSelection, text: str | None
    ) -> int:
        """Count the entries that ``search`` pages over.

        Args:
            manifest_id: The manifest.
            prefix: Only paths inside this directory; empty: every path.
            tags: Only entries that pass this filter.
            text: Only entries whose path or title contains this text, any case; ``None``: all.

        Returns:
            How many entries match.
        """
        ...
