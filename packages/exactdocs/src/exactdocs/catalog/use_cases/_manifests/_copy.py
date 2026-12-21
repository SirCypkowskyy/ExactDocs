"""Copy a version's active manifest as a pending one."""

from dataclasses import dataclass
from uuid import uuid4

from exactdocs.catalog.dtos import CopiedArticle, CopiedManifest, CopyManifestCommand
from exactdocs.catalog.errors import LibraryNotFoundError, VersionNotFoundError
from exactdocs.catalog.models import LibraryId, ManifestId, VersionRef
from exactdocs.catalog.ports.driven import LibraryRepository, ManifestCopier
from exactdocs_kernel import Clock


@dataclass(frozen=True, slots=True, kw_only=True)
class CopyManifestUseCase:
    """Implements ``ports.driving.CopyManifest``."""

    repository: LibraryRepository
    """Stores the libraries, their versions, settings and manual tags."""
    copier: ManifestCopier
    """Copies a version's active manifest."""
    clock: Clock
    """Tells the time that stamps what is stored and when the grace periods end."""

    async def __call__(self, command: CopyManifestCommand) -> CopiedManifest:
        """Copy the active manifest of the version as a pending one, created now.

        Args:
            command: The version and the parser version its articles must be stored by.

        Returns:
            The pending copy with its articles' texts.

        Raises:
            LibraryNotFoundError: The library is not in the catalog.
            VersionNotFoundError: The version is not imported, has no active manifest, or its texts
                are of another parser version.
        """
        library = await self.repository.get(LibraryId(command.library))
        if library is None:
            raise LibraryNotFoundError(command.library)
        ref = VersionRef(command.ref)
        if all(v.ref != ref for v in library.versions):
            raise VersionNotFoundError(str(library.id), command.ref)
        copied = await self.copier.copy_active(
            library.id,
            ref,
            ManifestId(uuid4().hex),
            at=self.clock.now(),
            content_version=command.content_version,
        )
        if copied is None:
            raise VersionNotFoundError(str(library.id), command.ref)
        manifest, articles = copied
        return CopiedManifest(
            manifest_id=manifest.id,
            library=str(library.id),
            ref=str(ref),
            kind=manifest.kind,
            commit_sha=manifest.commit_sha,
            articles=[
                CopiedArticle(
                    path=a.entry.path,
                    blob_sha=a.entry.blob_sha,
                    title=a.entry.title,
                    front_matter=a.entry.front_matter,
                    tags=list(a.entry.tags),
                    content=a.content,
                )
                for a in articles
            ],
        )
