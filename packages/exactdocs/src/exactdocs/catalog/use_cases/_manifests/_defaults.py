"""List every library's default version with its active manifest."""

from dataclasses import dataclass

from exactdocs.catalog.dtos import DefaultManifest, DefaultManifests
from exactdocs.catalog.ports.driven import LibraryRepository, ManifestRepository


@dataclass(frozen=True, slots=True, kw_only=True)
class ListDefaultManifestsUseCase:
    """Implements ``ports.driving.ListDefaultManifests``."""

    repository: LibraryRepository
    """Stores the libraries, their versions, settings and manual tags."""
    manifests: ManifestRepository
    """Stores the manifests with their articles, images and renames."""

    async def __call__(self) -> DefaultManifests:
        """Take every library's default version (one read) and its active manifest (batched).

        Returns:
            Each library's default version that has an active manifest, by library ID.
        """
        defaults = [
            (library, version)
            for library in await self.repository.list_all()
            if (version := library.default_version()) is not None
        ]
        active = await self.manifests.get_active_many([(lib.id, v.ref) for lib, v in defaults])
        return DefaultManifests(
            manifests=[
                DefaultManifest(
                    library=str(library.id),
                    ref=str(version.ref),
                    commit_sha=manifest.commit_sha,
                    manifest_id=manifest.id,
                    source_url=library.source_url,
                    host=library.host,
                )
                for library, version in sorted(defaults, key=lambda d: d[0].id.value)
                if (manifest := active.get((library.id, version.ref))) is not None
            ]
        )
