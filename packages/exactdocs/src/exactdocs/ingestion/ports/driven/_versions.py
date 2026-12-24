"""What the catalog and retrieval store of a version: files, tags and chunks."""

from collections.abc import Mapping, Sequence
from typing import Protocol

from exactdocs.ingestion.models import (
    ArticleChunk,
    ArticleTags,
    Collected,
    CopiedVersion,
    GitRename,
    ImportedTags,
    ImportedVersion,
    StoredArticle,
    StoredTags,
)


class VersionCopier(Protocol):
    """Copies what a version serves into a new pending manifest (the catalog, in its words)."""

    async def copy(self, library: str, ref: str, *, content_version: int) -> CopiedVersion | None:
        """Copy the version's active manifest (entries, tags, images, renames) as a pending one.

        Returns the copy with each article's stored text; ``None`` when the library or the
        version is unknown or serves nothing. Raises ``StoredTextOutdatedError``, copying
        nothing, when the articles were stored by another parser version than
        ``content_version``: their text is not what the parser gives now.

        Args:
            library: The library ID.
            ref: The version's ref.
            content_version: The parser version the copied text must have been stored by.

        Returns:
            The pending copy, or ``None``.
        """
        ...


class ImportedTagStore(Protocol):
    """The imported tags of what a version serves (the catalog, in ingestion's words)."""

    async def stored_tags(self, library: str, ref: str) -> StoredTags | None:
        """Return the active manifest of the version with its articles' tag sources.

        ``None`` when the library or the version is unknown, or the version serves nothing.

        Args:
            library: The library ID.
            ref: The version's ref.

        Returns:
            The manifest's ID and the tag sources of each article, or ``None``.
        """
        ...

    async def set_imported_tags(
        self, manifest_id: str, tags: Mapping[str, ImportedTags]
    ) -> ArticleTags:
        """Replace the imported tags and their sources of these articles, in one transaction.

        Only what differs is written; manual tags are kept. Returns every tag (imported and
        manual) of each given article the manifest has, changed or not: the chunk index must
        get the same.

        Args:
            manifest_id: The manifest.
            tags: The new imported tags with their sources, by article path.

        Returns:
            Every tag of each given article, by path.
        """
        ...


class StoredArticleSource(Protocol):
    """What earlier imports stored for a file (the catalog, in ingestion's words)."""

    async def find(
        self, library: str, ref: str, parser_version: int, files: Sequence[tuple[str, str]]
    ) -> Sequence[StoredArticle]:
        """Return what the library stored for these ``(path, blob SHA)`` files with this parser.

        ``ref`` is the version being imported: what it serves now is the likeliest match.

        Files nothing was stored for that way are left out. The importer asks for at most 500
        files per call.

        Args:
            library: The library ID.
            ref: The version being imported.
            parser_version: Only text stored by this parser version is returned.
            files: ``(path, blob SHA)`` of each file the import found.

        Returns:
            One stored article per file found, with its parsed text.
        """
        ...


class VersionPublisher(Protocol):
    """Publishes a version into the catalog in two steps: store (invisible), then activate."""

    async def store(self, version: ImportedVersion) -> str:
        """Store the version's articles as a pending manifest; return its ID. Nothing is served.

        Args:
            version: The imported version with its articles.

        Returns:
            The pending manifest's ID.
        """
        ...

    async def activate(self, manifest_id: str) -> None:
        """Make the pending manifest what its version serves, all at once.

        Args:
            manifest_id: The pending manifest.
        """
        ...

    async def apply_manual_tags(self, manifest_id: str) -> ArticleTags:
        """Give the pending manifest the manual tags its library has now (renames followed).

        Returns the articles that carry manual tags, with every tag they carry: the chunk index
        must get the same.

        Args:
            manifest_id: The pending manifest.

        Returns:
            Every tag of each article that has manual tags, by path.
        """
        ...

    async def replace_renames(
        self, library: str, ref: str, *, from_ref: str, renames: Sequence[GitRename]
    ) -> Mapping[str, ArticleTags]:
        """Make ``renames`` (from ``from_ref``) the rename map ``ref`` serves; re-tag the library.

        Renames into a path that is not an article of the version are left out. Every live
        manifest of the library is re-tagged (later versions follow the map too). Returns, per
        manifest ID, the articles that carry manual tags (or carried some) with their tags now,
        for the chunk index; empty when ``ref`` serves nothing.

        Args:
            library: The library ID.
            ref: The version whose rename map is replaced.
            from_ref: The version the renames start from.
            renames: The renames, old path to new path.

        Returns:
            The re-tagged articles, by manifest ID.
        """
        ...

    async def describe(
        self,
        *,
        library: str,
        ref: str,
        title: str | None,
        description: str | None,
        rules: Sequence[str],
    ) -> None:
        """Offer the title, description and rules found in an activated version.

        Title and description come from its ``context7.json``, else from the root README's
        heading and first paragraph; ``None`` means neither had one. ``rules`` are the
        ``context7.json`` rules (empty without a usable file). The catalog decides what to do
        with them: it only takes the default version's, and never replaces a title or
        description a user edited.

        Args:
            library: The library ID.
            ref: The activated version.
            title: The title found, or ``None``.
            description: The description found, or ``None``.
            rules: The ``context7.json`` rules.
        """
        ...

    async def discard(self, *, manifest_id: str | None, library: str) -> None:
        """Delete the library's pending manifests (only ``manifest_id``'s when given).

        Args:
            manifest_id: Only this pending manifest; ``None`` discards all of the library's.
            library: The library ID.
        """
        ...


class ChunkIndex(Protocol):
    """Where chunks are stored and searched (retrieval, in ingestion's words)."""

    async def known(
        self, config_hash: str, blob_shas: Sequence[str]
    ) -> Mapping[str, tuple[ArticleChunk, ...]]:
        """Return the stored chunks of blobs chunked under ``config_hash``; others are left out.

        Args:
            config_hash: The chunker's ``config_hash``.
            blob_shas: Git blob SHAs of the articles.

        Returns:
            The chunks, by blob SHA.
        """
        ...

    async def index(self, manifest_id: str, version: ImportedVersion) -> None:
        """Store and index the version's chunks of a pending manifest (before it is activated).

        Args:
            manifest_id: The pending manifest.
            version: The imported version with its chunked articles.
        """
        ...

    async def retag(self, manifest_id: str, tags: ArticleTags) -> None:
        """Make the chunks of these articles of the manifest carry these tags; no re-chunking.

        Args:
            manifest_id: The manifest.
            tags: Every tag of each article, by path.
        """
        ...

    async def discard(self, *, manifest_id: str | None, library: str) -> None:
        """Delete the library's pending chunks (only ``manifest_id``'s when given).

        Call it before the catalog's discard: it needs the catalog to still say "pending".

        Args:
            manifest_id: Only this pending manifest's; ``None`` discards all of the library's.
            library: The library ID.
        """
        ...

    async def remove(self, manifest_ids: Sequence[str]) -> None:
        """Delete the chunks of manifests the catalog has just deleted (and unused chunk sets).

        Args:
            manifest_ids: The deleted manifests.
        """
        ...


class Collector(Protocol):
    """Frees what one domain no longer needs; the collection job runs them in order."""

    async def collect(self, *, grace_seconds: int) -> Collected:
        """Delete what is unused and older than the grace period; say how many things.

        Args:
            grace_seconds: How long something stays after it became unused.

        Returns:
            How many things of each kind were deleted.
        """
