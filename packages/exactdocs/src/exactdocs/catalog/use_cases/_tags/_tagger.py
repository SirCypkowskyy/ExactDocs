"""Bring a manifest's manual tags in line with the ones users set for its library."""

from collections.abc import Mapping
from dataclasses import dataclass

from exactdocs.catalog.constants import MAX_RENAMES
from exactdocs.catalog.dtos import RetaggedManifest
from exactdocs.catalog.models import Manifest, ManifestId, ManifestRename, ManualTags, VersionRef
from exactdocs.catalog.ports.driven import LibraryRepository, ManifestRepository


@dataclass(frozen=True, slots=True, kw_only=True)
class ManualTagger:
    """Brings a manifest's manual tags in line with the ones users set for its library."""

    repository: LibraryRepository
    """Stores the libraries, their versions, settings and manual tags."""
    manifests: ManifestRepository
    """Stores the manifests with their articles, images and renames."""

    async def apply(
        self, manifest: Manifest, by_path: Mapping[str, tuple[str, ...]]
    ) -> RetaggedManifest:
        """Give the manifest's entries the manual tags that reach them (see ``ManualTags``).

        Args:
            manifest: The manifest to re-tag.
            by_path: The library's manual tags, by the path they were set on.

        Returns:
            The manifest's articles whose tags changed, with every tag they carry now.
        """
        origins = await self._origins(manifest) if by_path else {}
        wanted = ManualTags.reaching(origins, by_path)
        touched = await self.manifests.set_manual_tags(manifest.id, wanted)
        return RetaggedManifest.of(manifest.id, touched)

    async def _origins(self, manifest: Manifest) -> dict[str, set[str]]:
        """Map each path git saw renamed into ``manifest`` to every older path it came from.

        A rename names the version it came from; that version's own rename map is followed in
        turn, so a path is traced back across several versions (each step at most once).

        Args:
            manifest: The manifest whose renamed paths are traced.

        Returns:
            Each renamed path of the manifest with every older path it came from.
        """
        into: dict[ManifestId, dict[str, list[ManifestRename]]] = {}
        previous: dict[VersionRef, Manifest | None] = {}

        async def renamed_into(m: Manifest) -> dict[str, list[ManifestRename]]:
            """Read a manifest's renames once, by new path.

            Args:
                m: The manifest.

            Returns:
                Its renames, by the path they lead to.
            """
            if m.id not in into:
                by_new: dict[str, list[ManifestRename]] = {}
                for r in await self.manifests.list_renames(m.id, limit=MAX_RENAMES):
                    by_new.setdefault(r.new_path, []).append(r)
                into[m.id] = by_new
            return into[m.id]

        found: dict[str, set[str]] = {}
        for new, renames in (await renamed_into(manifest)).items():
            olds: set[str] = set()
            todo = [(manifest, r) for r in renames]
            seen: set[tuple[VersionRef, str]] = set()
            while todo:
                at, rename = todo.pop()
                olds.add(rename.old_path)
                step = (rename.from_ref, rename.old_path)
                # A branch's map is already chained over its syncs: it names the branch itself.
                if rename.from_ref == at.ref or step in seen:
                    continue
                seen.add(step)
                if rename.from_ref not in previous:
                    previous[rename.from_ref] = await self.manifests.get_active(
                        manifest.library, rename.from_ref
                    )
                if (before := previous[rename.from_ref]) is not None:
                    earlier = (await renamed_into(before)).get(rename.old_path, [])
                    todo += [(before, r) for r in earlier]
            found[new] = olds
        return found
