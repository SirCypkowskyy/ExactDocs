"""``ManifestRemoval``: removing pending, superseded, a version's or a library's manifests."""

from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import datetime

from exactdocs.catalog.adapters.driven.memory._manifests._reads import ManifestReads
from exactdocs.catalog.errors import LibraryNotFoundError, VersionNotFoundError
from exactdocs.catalog.kinds import ManifestState
from exactdocs.catalog.models import GarbageCollected, LibraryId, ManifestId, VersionRef


@dataclass(frozen=True, slots=True, kw_only=True)
class ManifestRemoval(ManifestReads):
    """What removes manifests: pending ones, superseded ones, a version's or a library's."""

    async def discard_pending(
        self,
        *,
        manifest_id: ManifestId | None,
        library_id: LibraryId | None,
        created_before: datetime | None,
    ) -> int:
        """Delete the pending manifests that match every given filter.

        Args:
            manifest_id: Only this manifest; ``None``: any.
            library_id: Only manifests of this library; ``None``: any.
            created_before: Only manifests stored before this time; ``None``: any.

        Returns:
            How many manifests were deleted.
        """
        doomed = [
            m.id
            for m in self.manifests.values()
            if m.state is ManifestState.PENDING
            and manifest_id in {None, m.id}
            and library_id in {None, m.library}
            and (created_before is None or m.created_at < created_before)
        ]
        for doomed_id in doomed:
            del self.manifests[doomed_id]
        return len(doomed)

    async def collect_garbage(self, *, superseded_before: datetime) -> GarbageCollected:
        """Delete manifests superseded before the cutoff, then texts no manifest uses.

        Args:
            superseded_before: The cutoff.

        Returns:
            How many manifests, texts and images were deleted.
        """
        old = [
            m.id
            for m in self.manifests.values()
            if m.state is ManifestState.SUPERSEDED
            and m.superseded_at is not None
            and m.superseded_at < superseded_before
        ]
        for old_id in old:
            del self.manifests[old_id]
        used = {e.content_key for m in self.manifests.values() for e in m.entries}
        unused = [key for key in self.contents if key not in used]
        for key in unused:
            del self.contents[key]
        shown = {i.blob_sha for m in self.manifests.values() for i in m.images}
        loose = [sha for sha in self.images if sha not in shown]
        for sha in loose:
            del self.images[sha]
        return GarbageCollected(manifests=len(old), contents=len(unused), images=len(loose))

    async def remove_version(self, library_id: LibraryId, ref: VersionRef) -> Sequence[ManifestId]:
        """Delete the version row and every manifest of the ref.

        Args:
            library_id: The library.
            ref: The exact ref.

        Returns:
            The deleted manifest IDs.

        Raises:
            LibraryNotFoundError: The library is not in the catalog.
            VersionNotFoundError: The library has no such version.
        """
        library = self.libraries.libraries.get(library_id)
        if library is None:
            raise LibraryNotFoundError(str(library_id))
        if all(v.ref != ref for v in library.versions):
            raise VersionNotFoundError(str(library_id), str(ref))
        doomed = [m.id for m in self.manifests.values() if (m.library, m.ref) == (library_id, ref)]
        for doomed_id in doomed:
            del self.manifests[doomed_id]
        kept = frozenset(v for v in library.versions if v.ref != ref)
        pinned = None if library.pinned_version == ref else library.pinned_version
        self.libraries.libraries[library_id] = replace(
            library, versions=kept, pinned_version=pinned
        )
        return doomed

    async def remove_library(self, library_id: LibraryId) -> Sequence[ManifestId]:
        """Delete the library and all its manifests.

        Args:
            library_id: The library.

        Returns:
            The deleted manifest IDs.

        Raises:
            LibraryNotFoundError: The library is not in the catalog.
        """
        if library_id not in self.libraries.libraries:
            raise LibraryNotFoundError(str(library_id))
        doomed = [m.id for m in self.manifests.values() if m.library == library_id]
        for doomed_id in doomed:
            del self.manifests[doomed_id]
        del self.libraries.libraries[library_id]
        self.libraries.manual_tags.pop(library_id, None)
        self.libraries.logos.pop(library_id, None)
        return doomed
