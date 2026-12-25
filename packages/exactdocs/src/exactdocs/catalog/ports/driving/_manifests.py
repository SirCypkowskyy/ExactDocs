"""What other domains ask about manifests: to store, activate, find, copy and collect them."""

from typing import Protocol

from exactdocs.catalog.dtos import (
    ActivatedManifest,
    ActivateManifestCommand,
    ActiveManifest,
    CollectGarbageCommand,
    CollectionResult,
    CopiedManifest,
    CopyManifestCommand,
    DefaultManifests,
    DiscardedManifests,
    DiscardPendingManifestsCommand,
    GetActiveManifestQuery,
    GetManifestStatesQuery,
    ManifestStates,
    StoredManifest,
    StoreManifestCommand,
)


class StoreManifest(Protocol):
    """Store a version's articles as a pending manifest; nothing changes for readers yet.

    Raises ``LibraryNotFoundError`` for an unknown library and a validation error for a
    malformed ref, SHA or path. Returns the manifest ID that ``ActivateManifest`` takes.
    """

    async def __call__(self, command: StoreManifestCommand) -> StoredManifest:
        """Run the use case.

        Args:
            command: The version, its articles, images, renames and instruction files.

        Returns:
            The pending manifest, for ``ActivateManifest``.
        """
        ...


class ActivateManifest(Protocol):
    """Make a pending manifest what its version serves, all at once.

    Activating the manifest that is already active succeeds without changes (so a replay after
    a crash is safe). Raises ``ManifestNotFoundError``; ``ManifestNotPendingError`` when it was
    superseded; ``ManifestOutdatedError`` when a newer manifest of the version is active. If
    anything fails, the previous manifest stays active.
    """

    async def __call__(self, command: ActivateManifestCommand) -> ActivatedManifest:
        """Run the use case.

        Args:
            command: The pending manifest.

        Returns:
            The manifest and the version it now serves.
        """
        ...


class DiscardPendingManifests(Protocol):
    """Delete the pending manifests that match the command's filters (never "all")."""

    async def __call__(self, command: DiscardPendingManifestsCommand) -> DiscardedManifests:
        """Run the use case.

        Args:
            command: The filters.

        Returns:
            How many pending manifests were deleted.
        """
        ...


class CollectGarbage(Protocol):
    """Delete manifests superseded longer ago than the grace period, and unused contents."""

    async def __call__(self, command: CollectGarbageCommand) -> CollectionResult:
        """Run the use case.

        Args:
            command: The grace period.

        Returns:
            How many manifests, texts and images were deleted.
        """
        ...


class GetManifestStates(Protocol):
    """Tell whether manifests are pending, active or superseded, for domains that hold their IDs."""

    async def __call__(self, query: GetManifestStatesQuery) -> ManifestStates:
        """Run the use case.

        Args:
            query: The manifest IDs.

        Returns:
            The state of each manifest found.
        """
        ...


class GetActiveManifest(Protocol):
    """Name the manifest that serves a version, for domains that hold manifest IDs."""

    async def __call__(self, query: GetActiveManifestQuery) -> ActiveManifest:
        """Run the use case.

        Args:
            query: The version.

        Returns:
            The version's commit and its active manifest, if any.
        """
        ...


class ListDefaultManifests(Protocol):
    """Name the active manifest of every library's default version, in one call.

    Libraries without a default version or without an active manifest are left out. The bulk
    form of ``GetLibrary`` + ``GetActiveManifest`` for domains that search all libraries.
    """

    async def __call__(self) -> DefaultManifests:
        """Run the use case.

        Returns:
            Each library's default version that has an active manifest, by library ID.
        """
        ...


class CopyManifest(Protocol):
    """Copy a version's active manifest into a new pending one, with its articles' stored text.

    For the importer, which re-chunks what a version serves after its chunking changed: it
    indexes the copy and activates it (or discards it), and readers see the old manifest until
    then. The ref must match exactly. Raises ``LibraryNotFoundError`` /
    ``VersionNotFoundError`` (also when the version serves nothing) and, copying nothing,
    ``StoredContentOutdatedError`` when the articles were stored by another parser version.
    """

    async def __call__(self, command: CopyManifestCommand) -> CopiedManifest:
        """Run the use case.

        Args:
            command: The version and the parser version its articles must be stored by.

        Returns:
            The pending copy with its articles' texts.
        """
        ...
