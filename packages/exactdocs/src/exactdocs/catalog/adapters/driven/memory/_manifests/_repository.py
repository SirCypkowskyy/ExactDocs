"""``InMemoryManifestRepository``: storing and activating a manifest, its tags and renames."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import datetime

from exactdocs.catalog.adapters.driven.memory._manifests._removal import ManifestRemoval
from exactdocs.catalog.errors import (
    LibraryNotFoundError,
    ManifestNotFoundError,
    ManifestNotPendingError,
    ManifestOutdatedError,
    VersionNotFoundError,
)
from exactdocs.catalog.kinds import ManifestState
from exactdocs.catalog.models import (
    ContentKey,
    Manifest,
    ManifestId,
    ManifestRename,
    ManualTag,
    RenameDirection,
    StoredImage,
    Version,
    VersionRef,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class InMemoryManifestRepository(ManifestRemoval):
    """Implements ``ports.driven.ManifestRepository``. For tests; activation moves a version."""

    async def add(
        self,
        manifest: Manifest,
        contents: Mapping[ContentKey, str],
        *,
        images: Mapping[str, StoredImage] | None = None,
        version_must_exist: bool = False,
    ) -> None:
        """Store a pending manifest, its texts and image blobs; stored ones stay as they are.

        Args:
            manifest: The pending manifest, with its entries and renames.
            contents: The article texts, by content key.
            images: The image bytes, by blob SHA.
            version_must_exist: Refuse unless the version is already imported.

        Raises:
            LibraryNotFoundError: The library is not in the catalog.
            VersionNotFoundError: The library has no such version.
        """
        library = self.libraries.libraries.get(manifest.library)
        if library is None:
            raise LibraryNotFoundError(str(manifest.library))
        if version_must_exist and all(v.ref != manifest.ref for v in library.versions):
            raise VersionNotFoundError(str(manifest.library), str(manifest.ref))
        for key, text in contents.items():
            self.contents.setdefault(key, text)
        for sha, image in (images or {}).items():
            self.images.setdefault(sha, image)
        self.manifests[manifest.id] = manifest

    async def set_manual_tags(
        self, manifest_id: ManifestId, tags: Mapping[str, tuple[ManualTag, ...]]
    ) -> Mapping[str, tuple[str, ...]]:
        """Set each entry's manual tags; report the entries that have or had some.

        Args:
            manifest_id: The manifest.
            tags: The manual tags of each path; a path left out gets none.

        Returns:
            The tags of each entry touched, by path.
        """
        found = self.manifests.get(manifest_id)
        if found is None:
            return {}
        entries = tuple(replace(e, manual_tags=tags.get(e.path, ())) for e in found.entries)
        touched = {
            new.path: new.all_tags
            for old, new in zip(found.entries, entries, strict=True)
            if old.manual_tags or new.manual_tags
        }
        self.manifests[manifest_id] = replace(found, entries=entries)
        return touched

    async def find_rename(
        self,
        manifest_id: ManifestId,
        path: str,
        direction: RenameDirection = RenameDirection.FORWARD,
    ) -> ManifestRename | None:
        """Return the rename of the old path, or (``BACK``) the first one into the new path.

        Args:
            manifest_id: The manifest.
            path: The old path (``FORWARD``) or the new one (``BACK``).
            direction: Which way to follow the path.

        Returns:
            The rename, or ``None``.
        """
        found = self.manifests.get(manifest_id)
        renames = sorted(found.renames, key=lambda r: r.old_path) if found else []
        back = direction is RenameDirection.BACK
        return next((r for r in renames if (r.new_path if back else r.old_path) == path), None)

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
        found = self.manifests.get(manifest_id)
        return tuple(sorted(found.renames, key=lambda r: r.old_path))[:limit] if found else ()

    async def replace_renames(
        self,
        manifest_id: ManifestId,
        renames: Sequence[ManifestRename],
        *,
        renamed_from: VersionRef | None,
    ) -> None:
        """Keep the renames into the manifest's entries, one per old path, as its whole map.

        Args:
            manifest_id: The manifest.
            renames: The new rename map.
            renamed_from: The version the map was detected against.
        """
        found = self.manifests.get(manifest_id)
        if found is None:
            return
        paths = {e.path for e in found.entries}
        kept: dict[str, ManifestRename] = {}
        for r in renames:
            if r.new_path in paths:
                kept.setdefault(r.old_path, r)
        self.manifests[manifest_id] = replace(
            found, renames=tuple(kept.values()), renamed_from=renamed_from
        )

    async def activate(self, manifest_id: ManifestId, *, at: datetime) -> Version:
        """Make a pending manifest the version's active one; all or nothing.

        Args:
            manifest_id: The manifest.
            at: When it is activated: the version's new ``imported_at``.

        Returns:
            The version as it is now.

        Raises:
            ManifestNotFoundError: No manifest has this ID.
            LibraryNotFoundError: The library is not in the catalog.
            ManifestNotPendingError: The manifest was superseded.
            ManifestOutdatedError: A newer manifest of the version is active.
        """
        manifest = self.manifests.get(manifest_id)
        if manifest is None:
            raise ManifestNotFoundError(manifest_id)
        library = self.libraries.libraries.get(manifest.library)
        if library is None:
            raise LibraryNotFoundError(str(manifest.library))
        if manifest.state is ManifestState.ACTIVE:
            return next(v for v in library.versions if v.ref == manifest.ref)
        if manifest.state is not ManifestState.PENDING:
            raise ManifestNotPendingError(manifest_id, manifest.state)
        current = self._active(manifest.library, manifest.ref)
        if current is not None and current.created_at > manifest.created_at:
            raise ManifestOutdatedError(manifest_id)
        earlier = next((v for v in library.versions if v.ref == manifest.ref), None)
        version = Version(
            ref=manifest.ref,
            kind=manifest.kind,
            commit_sha=manifest.commit_sha,
            imported_at=at,
            origin=manifest.origin if earlier is None else earlier.origin,
        )
        changed = {manifest_id: replace(manifest, state=ManifestState.ACTIVE)}
        if current is not None:
            changed[current.id] = replace(current, state=ManifestState.SUPERSEDED, superseded_at=at)
        moved = replace(
            library,
            versions=frozenset({v for v in library.versions if v.ref != manifest.ref} | {version}),
        )
        before = dict(self.manifests)
        try:
            self.manifests.update(changed)
            self.libraries.libraries[library.id] = moved
        except BaseException:
            self.manifests.clear()
            self.manifests.update(before)
            raise
        return version
