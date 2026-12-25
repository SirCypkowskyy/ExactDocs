"""``ManifestReads``: the stored manifests and what they hold."""

from collections import Counter
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field, replace

from exactdocs.catalog.adapters.driven.memory._libraries import InMemoryLibraryRepository
from exactdocs.catalog.adapters.driven.memory._manifests._light import light
from exactdocs.catalog.kinds import ManifestState
from exactdocs.catalog.models import (
    ContentKey,
    LibraryId,
    Manifest,
    ManifestEntry,
    ManifestId,
    StoredArticle,
    StoredImage,
    TagSelection,
    VersionRef,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class ManifestReads:
    """The state of ``InMemoryManifestRepository``, and what reads it."""

    libraries: InMemoryLibraryRepository
    """The libraries the manifests belong to; activation moves their versions."""
    manifests: dict[ManifestId, Manifest] = field(default_factory=dict)
    """The manifests, by ID, with their entries, renames and images."""
    contents: dict[ContentKey, str] = field(default_factory=dict)
    """The article texts, by content key."""
    images: dict[str, StoredImage] = field(default_factory=dict)
    """The image bytes, by blob SHA."""

    async def get(self, manifest_id: ManifestId) -> Manifest | None:
        """Return the manifest without its entries, or ``None``.

        Args:
            manifest_id: The manifest.

        Returns:
            The manifest, or ``None``.
        """
        found = self.manifests.get(manifest_id)
        return light(found) if found else None

    async def get_many(self, manifest_ids: Collection[ManifestId]) -> Mapping[ManifestId, Manifest]:
        """Return the manifests (without entries) that exist, by ID; unknown IDs are left out.

        Args:
            manifest_ids: The manifests.

        Returns:
            The manifests found, by ID.
        """
        return {i: light(self.manifests[i]) for i in manifest_ids if i in self.manifests}

    async def get_active(self, library_id: LibraryId, ref: VersionRef) -> Manifest | None:
        """Return the version's active manifest without its entries, or ``None``.

        Args:
            library_id: The library.
            ref: The exact ref.

        Returns:
            The active manifest, or ``None``.
        """
        found = self._active(library_id, ref)
        return light(found) if found else None

    async def get_active_many(
        self, versions: Sequence[tuple[LibraryId, VersionRef]]
    ) -> Mapping[tuple[LibraryId, VersionRef], Manifest]:
        """Return the active manifests (without entries) of these versions, by (library, ref).

        Args:
            versions: The versions, as ``(library, ref)``.

        Returns:
            The active manifests found, by version.
        """
        found = {v: await self.get_active(*v) for v in versions}
        return {v: m for v, m in found.items() if m is not None}

    async def list_entries(
        self,
        manifest_id: ManifestId,
        *,
        prefix: str,
        tags: TagSelection,
        after: str | None,
        limit: int,
    ) -> Sequence[ManifestEntry]:
        """Return up to ``limit`` entries inside ``prefix`` sorted by path, after the path.

        Args:
            manifest_id: The manifest.
            prefix: Only paths inside this directory; empty: every path.
            tags: Only entries that pass this filter.
            after: Only paths after this one; ``None`` from the start.
            limit: The most entries returned.

        Returns:
            The entries, sorted by path.
        """
        found = self.manifests.get(manifest_id)
        entries = found.entries if found else ()
        inside = (
            e
            for e in entries
            if (not prefix or e.path == prefix or e.path.startswith(f"{prefix}/"))
            and tags.keeps(e.all_tags)
        )
        later = sorted((e for e in inside if after is None or e.path > after), key=lambda e: e.path)
        return tuple(later[:limit])

    async def list_live(self, library_id: LibraryId) -> Sequence[Manifest]:
        """Return the library's pending and active manifests, without entries.

        Args:
            library_id: The library.

        Returns:
            The pending and active manifests.
        """
        live = {ManifestState.PENDING, ManifestState.ACTIVE}
        return tuple(
            light(m) for m in self.manifests.values() if m.library == library_id and m.state in live
        )

    async def list_paths(self, manifest_id: ManifestId, *, limit: int) -> Sequence[str]:
        """Return up to ``limit`` article paths of the manifest, sorted.

        Args:
            manifest_id: The manifest.
            limit: The most paths returned.

        Returns:
            The paths, sorted.
        """
        found = self.manifests.get(manifest_id)
        return tuple(sorted(e.path for e in found.entries))[:limit] if found else ()

    async def count_tags(self, manifest_id: ManifestId, *, limit: int) -> Sequence[tuple[str, int]]:
        """Return up to ``limit`` ``(tag, article count)`` pairs, most used first, then by name.

        Args:
            manifest_id: The manifest.
            limit: The most tags returned.

        Returns:
            The tags with their article counts.
        """
        found = self.manifests.get(manifest_id)
        counts = Counter(tag for e in found.entries for tag in e.all_tags) if found else Counter()
        return tuple(sorted(counts.items(), key=lambda item: (-item[1], item[0])))[:limit]

    async def get_article(
        self, library_id: LibraryId, ref: VersionRef, path: str
    ) -> StoredArticle | None:
        """Return one article of the version's active manifest, or ``None``.

        Args:
            library_id: The library.
            ref: The exact ref.
            path: The article's path.

        Returns:
            The article with its text, or ``None``.
        """
        manifest = self._active(library_id, ref)
        entry = next((e for e in manifest.entries if e.path == path), None) if manifest else None
        if manifest is None or entry is None:
            return None
        return StoredArticle(
            manifest_id=manifest.id,
            commit_sha=manifest.commit_sha,
            entry=entry,
            content=self.contents[entry.content_key],
        )

    async def get_image(
        self, library_id: LibraryId, ref: VersionRef, path: str, *, with_data: bool = True
    ) -> StoredImage | None:
        """Return the image at ``path`` of the version's active manifest, or ``None``.

        Args:
            library_id: The library.
            ref: The exact ref.
            path: The image's path.
            with_data: Whether to read the bytes.

        Returns:
            The image, or ``None``.
        """
        manifest = self._active(library_id, ref)
        held = next((i for i in manifest.images if i.path == path), None) if manifest else None
        found = self.images.get(held.blob_sha) if held else None
        return found if found is None or with_data else replace(found, data=b"")

    def _active(self, library_id: LibraryId, ref: VersionRef) -> Manifest | None:
        """Find the version's active manifest, with its entries.

        Args:
            library_id: The library.
            ref: The exact ref.

        Returns:
            The active manifest, or ``None``.
        """
        return next(
            (
                m
                for m in self.manifests.values()
                if (m.library, m.ref, m.state) == (library_id, ref, ManifestState.ACTIVE)
            ),
            None,
        )
