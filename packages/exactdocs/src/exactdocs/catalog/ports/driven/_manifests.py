"""What the catalog needs to store, change, copy and remove manifests."""

from collections.abc import Mapping, Sequence
from datetime import datetime
from typing import Protocol

from exactdocs.catalog.models import (
    ContentKey,
    GarbageCollected,
    LibraryId,
    Manifest,
    ManifestId,
    ManifestRename,
    ManualTag,
    RenameDirection,
    StoredArticle,
    StoredImage,
    Version,
    VersionRef,
)
from exactdocs.catalog.ports.driven._manifest_reads import ManifestReads


class ManifestRepository(ManifestReads, Protocol):
    """Persistence for manifests and the article texts they share, keyed by content key."""

    async def add(
        self,
        manifest: Manifest,
        contents: Mapping[ContentKey, str],
        *,
        images: Mapping[str, StoredImage] | None = None,
        version_must_exist: bool = False,
    ) -> None:
        """Store a pending manifest with its entries, renames, texts and image blobs.

        One transaction. A text whose key is already stored is left as it is (idempotent); so
        is an image blob (``images`` is keyed by blob SHA; the manifest lists which path holds
        which blob).
        With ``version_must_exist`` the version row is checked in the same transaction and
        ``VersionNotFoundError`` raised when it is missing: a removal either comes first (this
        fails) or later (it deletes this pending manifest, so activating it fails). Either way a
        re-sync cannot bring back a removed version.

        Args:
            manifest: The pending manifest, with its entries and renames.
            contents: The article texts, by content key.
            images: The image bytes, by blob SHA.
            version_must_exist: Refuse unless the version is already imported.
        """
        ...

    async def set_manual_tags(
        self, manifest_id: ManifestId, tags: Mapping[str, tuple[ManualTag, ...]]
    ) -> Mapping[str, tuple[str, ...]]:
        """Give every entry of the manifest the manual tags ``tags`` names for its path (or none).

        Imported tags are kept. Returns the ``all_tags`` of each entry that has manual tags now or
        had some before, so the copies kept elsewhere can be brought in line with it.

        Args:
            manifest_id: The manifest.
            tags: The manual tags of each path; a path left out gets none.

        Returns:
            The tags of each entry touched, by path.
        """
        ...

    async def find_rename(
        self,
        manifest_id: ManifestId,
        path: str,
        direction: RenameDirection = RenameDirection.FORWARD,
    ) -> ManifestRename | None:
        """Return the rename stored with the manifest that ``path`` is on, or ``None``.

        ``FORWARD``: ``path`` is an old path. ``BACK``: a new path, and the rename that made it
        is returned (the first by old path).

        Args:
            manifest_id: The manifest.
            path: The old path (``FORWARD``) or the new one (``BACK``).
            direction: Which way to follow the path.

        Returns:
            The rename, or ``None``.
        """
        ...

    async def list_renames(
        self, manifest_id: ManifestId, *, limit: int
    ) -> Sequence[ManifestRename]:
        """Return up to ``limit`` renames of the manifest, sorted by old path.

        Args:
            manifest_id: The manifest.
            limit: The most renames returned.

        Returns:
            The renames, sorted by old path.
        """
        ...

    async def replace_renames(
        self,
        manifest_id: ManifestId,
        renames: Sequence[ManifestRename],
        *,
        renamed_from: VersionRef | None,
    ) -> None:
        """Make ``renames`` the manifest's whole rename map, in one transaction.

        Renames whose new path is not an entry of the manifest are left out; so is a second
        rename of an old path (the first one counts). An unknown manifest is left alone.

        Args:
            manifest_id: The manifest.
            renames: The new rename map.
            renamed_from: The version the map was detected against (``Manifest.renamed_from``).
        """
        ...

    async def activate(self, manifest_id: ManifestId, *, at: datetime) -> Version:
        """Make a pending manifest the version's active one, atomically.

        In one transaction: the previous active manifest becomes superseded, this one active,
        and the version is created or moved to the manifest's commit (``imported_at`` is
        ``at``). Activating the manifest that is already active changes nothing and returns the
        version (a replay after a crash succeeds). Raises ``ManifestNotFoundError``,
        ``ManifestNotPendingError`` (superseded), or ``ManifestOutdatedError`` when the active
        manifest was created after this one. On any failure the previous manifest stays active.

        Args:
            manifest_id: The manifest.
            at: When it is activated: the version's new ``imported_at``.

        Returns:
            The version as it is now.
        """
        ...

    async def discard_pending(
        self,
        *,
        manifest_id: ManifestId | None,
        library_id: LibraryId | None,
        created_before: datetime | None,
    ) -> int:
        """Delete the pending manifests that match every given filter; return how many.

        Args:
            manifest_id: Only this manifest; ``None``: any.
            library_id: Only manifests of this library; ``None``: any.
            created_before: Only manifests stored before this time; ``None``: any.

        Returns:
            How many manifests were deleted.
        """
        ...

    async def collect_garbage(self, *, superseded_before: datetime) -> GarbageCollected:
        """Delete manifests superseded before the cutoff, then texts and images no manifest uses.

        Args:
            superseded_before: The cutoff.

        Returns:
            How many manifests, texts and images were deleted.
        """
        ...

    async def remove_version(self, library_id: LibraryId, ref: VersionRef) -> Sequence[ManifestId]:
        """Delete the version row and every manifest of the ref (any state), in one transaction.

        Returns the deleted manifest IDs. Raises ``VersionNotFoundError`` when the library has no
        such version; the manifests and the version go together, never one without the other.
        A pin on the ref is cleared in the same transaction, so a later import does not re-pin it.

        Args:
            library_id: The library.
            ref: The exact ref.

        Returns:
            The deleted manifest IDs.
        """
        ...

    async def remove_library(self, library_id: LibraryId) -> Sequence[ManifestId]:
        """Delete the library, its versions and all its manifests, in one transaction.

        Returns the deleted manifest IDs. Raises ``LibraryNotFoundError``.

        Args:
            library_id: The library.

        Returns:
            The deleted manifest IDs.
        """
        ...


class ManifestCopier(Protocol):
    """Copies a version's active manifest into a new pending one (re-chunking what it serves).

    Split from ``ManifestRepository`` for the same reason as ``ImportedTagWriter`` (PLR0904):
    same tables, same transaction rules.
    """

    async def copy_active(
        self,
        library_id: LibraryId,
        ref: VersionRef,
        new_id: ManifestId,
        *,
        at: datetime,
        content_version: int,
    ) -> tuple[Manifest, Sequence[StoredArticle]] | None:
        """Store a pending copy of the version's active manifest, in one transaction.

        The copy, ``new_id`` created ``at``, has the same commit, entries (tags, manual tags and
        front matter included), images, renames and instruction files. Returns it (without
        entries) with each article as a reader gets it, by path; ``None`` when the version has no
        active manifest. Raises ``StoredContentOutdatedError`` and copies nothing when an entry was
        stored by another parser version than ``content_version``.

        Args:
            library_id: The library.
            ref: The exact ref.
            new_id: The copy's ID.
            at: The copy's creation time.
            content_version: The parser version the texts must be stored by.

        Returns:
            The copy and its articles, or ``None``.
        """
        ...
