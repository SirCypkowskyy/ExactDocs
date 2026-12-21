"""Store a version's articles as a pending manifest."""

import asyncio
from dataclasses import dataclass
from uuid import uuid4

from exactdocs.catalog.dtos import StoredManifest, StoreManifestCommand
from exactdocs.catalog.errors import (
    ConflictingContentError,
    ConflictingImageError,
    LibraryNotFoundError,
)
from exactdocs.catalog.models import (
    ContentKey,
    LibraryId,
    Manifest,
    ManifestEntry,
    ManifestId,
    ManifestImage,
    ManifestInstruction,
    ManifestRename,
    StoredImage,
    VersionRef,
)
from exactdocs.catalog.ports.driven import LibraryRepository, ManifestRepository
from exactdocs.catalog.use_cases._renames._chains import renamed_from
from exactdocs_kernel import Clock


@dataclass(frozen=True, slots=True, kw_only=True)
class StoreManifestUseCase:
    """Implements ``ports.driving.StoreManifest``."""

    repository: LibraryRepository
    """Stores the libraries, their versions, settings and manual tags."""
    manifests: ManifestRepository
    """Stores the manifests with their articles, images and renames."""
    clock: Clock
    """Tells the time that stamps what is stored and when the grace periods end."""

    async def __call__(self, command: StoreManifestCommand) -> StoredManifest:
        """Store the articles as a pending manifest, invisible until it is activated.

        Args:
            command: The version, its articles, images, renames and instruction files.

        Returns:
            The pending manifest, for ``ActivateManifest``.

        Raises:
            LibraryNotFoundError: The library is not in the catalog.
        """
        library_id = LibraryId(command.library)
        if await self.repository.get(library_id) is None:
            raise LibraryNotFoundError(command.library)
        manifest, contents, images = await asyncio.to_thread(self._build, command, library_id)
        await self.manifests.add(
            manifest, contents, images=images, version_must_exist=command.must_exist
        )
        return StoredManifest.from_model(manifest)

    def _build(
        self, command: StoreManifestCommand, library_id: LibraryId
    ) -> tuple[Manifest, dict[ContentKey, str], dict[str, StoredImage]]:
        """Build the manifest and its texts: CPU-bound for a big version, so run in a thread.

        Args:
            command: What to store.
            library_id: The library, checked to exist.

        Returns:
            The pending manifest, its texts by content key and its images by blob SHA.

        Raises:
            ConflictingContentError: Two articles of one blob and content version differ in text.
            ConflictingImageError: Two images of one blob SHA differ in type or bytes.
        """
        manifest = Manifest(
            id=ManifestId(uuid4().hex),
            library=library_id,
            ref=VersionRef(command.ref),
            kind=command.kind,
            commit_sha=command.commit_sha,
            created_at=self.clock.now(),
            origin=command.origin,
            renames=tuple(
                ManifestRename(
                    from_ref=VersionRef(r.from_ref),
                    old_path=r.old_path,
                    new_path=r.new_path,
                    similarity=r.similarity,
                )
                for r in command.renames
            ),
            renamed_from=renamed_from(command.renamed_from, command.renames),
            entries=tuple(
                sorted(
                    (
                        ManifestEntry(
                            path=a.path,
                            blob_sha=a.blob_sha,
                            content_version=a.content_version,
                            title=a.title,
                            tags=tuple(a.tags),
                            sources=None if a.tag_sources is None else a.tag_sources.to_model(),
                            front_matter=a.front_matter,
                            size=len(a.content.encode()),
                        )
                        for a in command.articles
                    ),
                    key=lambda entry: entry.path,
                )
            ),
            images=tuple(
                sorted(
                    (
                        ManifestImage(
                            path=i.path,
                            blob_sha=i.blob_sha,
                            content_type=i.content_type,
                            size=len(i.data),
                        )
                        for i in command.images
                    ),
                    key=lambda image: image.path,
                )
            ),
            instructions=tuple(
                ManifestInstruction(path=i.path, content=i.content)
                for i in sorted(command.instructions, key=lambda i: i.path)
            ),
        )
        contents: dict[ContentKey, str] = {}
        for a in command.articles:
            if contents.setdefault((a.blob_sha, a.content_version), a.content) != a.content:
                raise ConflictingContentError(a.blob_sha)
        images: dict[str, StoredImage] = {}
        for i in command.images:
            stored = StoredImage(blob_sha=i.blob_sha, content_type=i.content_type, data=i.data)
            if images.setdefault(i.blob_sha, stored) != stored:
                raise ConflictingImageError(i.blob_sha)
        return manifest, contents, images
