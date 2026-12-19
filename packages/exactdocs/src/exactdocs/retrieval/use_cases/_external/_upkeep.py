"""Compare the external backends with the stored chunks, and write them again (#352)."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from exactdocs.retrieval.errors import UnknownIndexVersionError
from exactdocs.retrieval.models import (
    DriftKind,
    EmbeddingSpaceId,
    HeldVersion,
    IndexDrift,
    IndexedManifest,
    IndexKind,
    RebuiltVersions,
    SpaceState,
    VersionDrift,
)
from exactdocs.retrieval.use_cases._external._indexes import ExternalIndexes


@dataclass(frozen=True, slots=True, kw_only=True)
class ExternalUpkeep:
    """Finds what the external backends miss or still hold, and writes them from the database.

    The database is the source of truth, so both directions read it: the drift check counts
    what each version should have, a rebuild writes every version in scope again.
    """

    indexes: ExternalIndexes
    """The backends, the stored chunks and the writes that keep them in step."""

    async def scoped(self, library: str | None, ref: str | None) -> list[IndexedManifest]:
        """List the indexed versions in scope, in a stable order.

        Args:
            library: Only this library's (any letter case).
            ref: Only this version.

        Returns:
            The versions, by version ID then manifest ID.
        """
        manifests = await self.indexes.chunks.find_manifests(
            manifest_id=None,
            library=None if library is None else library.lower(),
            indexed_before=None,
        )
        if ref is not None:
            manifests = [m for m in manifests if m.version_id == f"{m.library}/{ref}"]
        return sorted(manifests, key=lambda m: (m.version_id, m.manifest_id))

    async def drift(self, library: str | None, ref: str | None) -> IndexDrift:
        """Compare every backend with the stored chunks of the versions in scope.

        Args:
            library: Only this library's (any letter case).
            ref: Only this version (no orphans are reported then).

        Returns:
            Every version that drifted.
        """
        indexes = self.indexes
        found: list[VersionDrift] = []
        checked = 0
        lib = None if library is None else library.lower()
        if indexes.search is not None:
            held = await indexes.search.held(lib)  # first: a version imported meanwhile is known
            manifests = await self.scoped(library, ref)
            counts = {
                m.manifest_id: (await indexes.chunks.counts(m.manifest_id)).chunks
                for m in manifests
            }
            found += self._drifted(IndexKind.SEARCH, manifests, counts, held, orphans=ref is None)
            checked += len(manifests)
        vectors, store = indexes.vectors, indexes.store
        if vectors is not None and store is not None:
            for space in await indexes.live_spaces():
                held = await vectors.held(space.id, lib)
                manifests = await self.scoped(library, ref)
                coverage = await store.coverage_many(space.id, [m.manifest_id for m in manifests])
                embedded = {m: c.embedded for m, c in coverage.items()}
                found += self._drifted(
                    IndexKind.VECTORS,
                    manifests,
                    embedded,
                    held,
                    orphans=ref is None,
                    space_id=space.id,
                )
                checked += len(manifests)
        return IndexDrift(versions=tuple(found), checked=checked, kinds=indexes.kinds)

    async def rebuild(self, library: str | None, ref: str | None) -> RebuiltVersions:
        """Write the versions in scope again, then delete what only the backends still hold.

        Args:
            library: Only this library's (any letter case).
            ref: Only this version (nothing is deleted then).

        Returns:
            What was written and deleted.

        Raises:
            UnknownIndexVersionError: ``ref`` names no indexed version in scope.
        """
        indexes = self.indexes
        manifests = await self.scoped(library, ref)
        if ref is not None and not manifests:
            raise UnknownIndexVersionError(library, ref)
        if not indexes.kinds:
            return RebuiltVersions(versions=0, search_entries=0, vector_entries=0, orphans=0)
        search, vectors = 0, 0
        for manifest in manifests:
            written = await indexes.put_version(manifest)
            search, vectors = search + written[0], vectors + written[1]
        orphans = 0 if ref is not None else await self._delete_orphans(library)
        return RebuiltVersions(
            versions=len(manifests), search_entries=search, vector_entries=vectors, orphans=orphans
        )

    async def _delete_orphans(self, library: str | None) -> int:
        """Delete the versions only the backends hold, and the spaces the store retired.

        What the backends hold is read before the database's versions, so a version imported
        meanwhile (database first, then the backends) is never taken for an orphan.

        Args:
            library: Only this library's (any letter case).

        Returns:
            How many versions were deleted.
        """
        indexes = self.indexes
        lib = None if library is None else library.lower()
        held: set[str] = set()
        if indexes.search is not None:
            held |= {h.manifest_id for h in await indexes.search.held(lib)}
        vectors, store = indexes.vectors, indexes.store
        if vectors is not None:
            for space in await indexes.live_spaces():
                held |= {h.manifest_id for h in await vectors.held(space.id, lib)}
        known = {m.manifest_id for m in await self.scoped(library, None)}
        orphans = held - known
        await indexes.forget(sorted(orphans))
        if vectors is not None and store is not None and library is None:
            for space in await store.spaces():
                if space.state is SpaceState.RETIRED:
                    await indexes.drop_space(space.id)
        return len(orphans)

    @staticmethod
    def _drifted(
        kind: IndexKind,
        manifests: Sequence[IndexedManifest],
        expected: Mapping[str, int],
        held: Sequence[HeldVersion],
        *,
        orphans: bool,
        space_id: EmbeddingSpaceId | None = None,
    ) -> list[VersionDrift]:
        """Compare what a backend holds with what the stored chunks give.

        Args:
            kind: The index compared.
            manifests: The versions in scope, as the database has them.
            expected: Entries each version should have (a version without any is left out).
            held: What the backend holds, in the same scope.
            orphans: Also report versions only the backend holds (the scope is not one version).
            space_id: The embedding space, for the vector index.

        Returns:
            Every version that drifted.
        """
        by_id = {h.manifest_id: h for h in held}
        found: list[VersionDrift] = []
        for manifest in manifests:
            want = expected.get(manifest.manifest_id, 0)
            have = by_id[manifest.manifest_id].entries if manifest.manifest_id in by_id else 0
            if have >= want:
                continue
            found.append(
                VersionDrift(
                    kind=kind,
                    drift=DriftKind.INCOMPLETE if have else DriftKind.MISSING,
                    manifest_id=manifest.manifest_id,
                    library=manifest.library,
                    version_id=manifest.version_id,
                    expected=want,
                    held=have,
                    space_id=space_id,
                )
            )
        if orphans:
            known = {m.manifest_id for m in manifests}
            found += [
                VersionDrift(
                    kind=kind,
                    drift=DriftKind.ORPHANED,
                    manifest_id=h.manifest_id,
                    library=h.library,
                    version_id=None,
                    expected=0,
                    held=h.entries,
                    space_id=space_id,
                )
                for h in held
                if h.manifest_id not in known
            ]
        return found
