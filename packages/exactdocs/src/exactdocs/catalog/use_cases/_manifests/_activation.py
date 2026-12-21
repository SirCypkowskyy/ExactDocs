"""Flip a version to a manifest in one transaction."""

from dataclasses import dataclass, replace

from exactdocs.catalog.dtos import ActivatedManifest, ActivateManifestCommand, ResolvedVersion
from exactdocs.catalog.errors import LibraryNotFoundError, ManifestNotFoundError
from exactdocs.catalog.models import ManifestId
from exactdocs.catalog.ports.driven import LibraryRepository, ManifestRepository
from exactdocs_kernel import Clock


@dataclass(frozen=True, slots=True, kw_only=True)
class ActivateManifestUseCase:
    """Implements ``ports.driving.ActivateManifest``."""

    repository: LibraryRepository
    """Stores the libraries, their versions, settings and manual tags."""
    manifests: ManifestRepository
    """Stores the manifests with their articles, images and renames."""
    clock: Clock
    """Tells the time that stamps what is stored and when the grace periods end."""

    async def __call__(self, command: ActivateManifestCommand) -> ActivatedManifest:
        """Flip the version to the manifest in one transaction (see the driven port).

        Args:
            command: The pending manifest.

        Returns:
            The manifest and the version it now serves.

        Raises:
            ManifestNotFoundError: No manifest has this ID.
            LibraryNotFoundError: Its library was removed.
        """
        manifest_id = ManifestId(command.manifest_id)
        manifest = await self.manifests.get(manifest_id)
        if manifest is None:
            raise ManifestNotFoundError(command.manifest_id)
        library = await self.repository.get(manifest.library)
        if library is None:
            raise LibraryNotFoundError(str(manifest.library))
        version = await self.manifests.activate(manifest_id, at=self.clock.now())
        moved = replace(
            library,
            versions=frozenset({v for v in library.versions if v.ref != version.ref} | {version}),
        )
        return ActivatedManifest(
            manifest_id=command.manifest_id,
            version=ResolvedVersion.from_library(moved, version),
        )
