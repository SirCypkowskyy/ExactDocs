"""``ManifestPorts``: the use cases that store, activate, copy and collect manifests."""

from dataclasses import dataclass
from typing import Self

from exactdocs.catalog.ports.driven import LibraryRepository, ManifestCopier, ManifestRepository
from exactdocs.catalog.ports.driving import (
    ActivateManifest,
    CollectGarbage,
    CopyManifest,
    DiscardPendingManifests,
    GetActiveManifest,
    GetManifestStates,
    ListDefaultManifests,
    StoreManifest,
)
from exactdocs.catalog.use_cases import (
    ActivateManifestUseCase,
    CollectGarbageUseCase,
    CopyManifestUseCase,
    DiscardPendingManifestsUseCase,
    GetActiveManifestUseCase,
    GetManifestStatesUseCase,
    ListDefaultManifestsUseCase,
    StoreManifestUseCase,
)
from exactdocs_kernel import Clock


@dataclass(frozen=True, slots=True, kw_only=True)
class ManifestPorts:
    """Manifests, the ports of ``CatalogModule`` with the same names."""

    store_manifest: StoreManifest
    """Store a version's articles as a pending manifest; nothing changes for readers yet."""
    activate_manifest: ActivateManifest
    """Make a pending manifest what its version serves, all at once."""
    discard_pending_manifests: DiscardPendingManifests
    """Delete the pending manifests that match the command's filters (never "all")."""
    collect_garbage: CollectGarbage
    """Delete manifests superseded longer ago than the grace period, and unused contents."""
    get_manifest_states: GetManifestStates
    """Tell whether manifests are pending, active or superseded, for domains that hold their IDs."""
    get_active_manifest: GetActiveManifest
    """Name the manifest that serves a version, for domains that hold manifest IDs."""
    list_default_manifests: ListDefaultManifests
    """Name the active manifest of every library's default version, in one call."""
    copy_manifest: CopyManifest
    """Copy a version's active manifest into a new pending one, with its articles' stored text."""

    @classmethod
    def build(
        cls,
        *,
        repository: LibraryRepository,
        manifests: ManifestRepository,
        copier: ManifestCopier,
        clock: Clock,
    ) -> Self:
        """Build the manifest use cases.

        Args:
            repository: Stores the libraries and their versions.
            manifests: Stores the manifests with their articles, images and renames.
            copier: Copies a version's active manifest.
            clock: Tells the time.

        Returns:
            The manifest use cases.
        """
        return cls(
            store_manifest=StoreManifestUseCase(
                repository=repository, manifests=manifests, clock=clock
            ),
            activate_manifest=ActivateManifestUseCase(
                repository=repository, manifests=manifests, clock=clock
            ),
            discard_pending_manifests=DiscardPendingManifestsUseCase(
                manifests=manifests, clock=clock
            ),
            collect_garbage=CollectGarbageUseCase(manifests=manifests, clock=clock),
            get_manifest_states=GetManifestStatesUseCase(manifests=manifests),
            get_active_manifest=GetActiveManifestUseCase(
                repository=repository, manifests=manifests
            ),
            list_default_manifests=ListDefaultManifestsUseCase(
                repository=repository, manifests=manifests
            ),
            copy_manifest=CopyManifestUseCase(repository=repository, copier=copier, clock=clock),
        )
