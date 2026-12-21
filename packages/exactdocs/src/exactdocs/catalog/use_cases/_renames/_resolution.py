"""Look a path up in the renames stored with a version's active manifest."""

from dataclasses import dataclass

from exactdocs.catalog.constants import MAX_SIMILARITY
from exactdocs.catalog.dtos import RenamedPath, ResolveRenamedPathQuery
from exactdocs.catalog.kinds import ManifestState
from exactdocs.catalog.models import Access, LibraryId, ManifestId, RenameDirection, VersionRef
from exactdocs.catalog.ports.driven import (
    AccessPolicy,
    ArticleTitleFinder,
    LibraryRepository,
    ManifestRepository,
)
from exactdocs.catalog.use_cases._lookups import find_version, require
from exactdocs.catalog.use_cases._renames._chains import chain, renames_manifest


@dataclass(frozen=True, slots=True, kw_only=True)
class ResolveRenamedPathUseCase:
    """Implements ``ports.driving.ResolveRenamedPath``."""

    repository: LibraryRepository
    """Stores the libraries, their versions, settings and manual tags."""
    manifests: ManifestRepository
    """Stores the manifests with their articles, images and renames."""
    titles: ArticleTitleFinder
    """Confirms the path a chain ends at is an article of the version asked for."""
    access: AccessPolicy
    """Decides what the caller may do with the library."""

    async def __call__(self, query: ResolveRenamedPathQuery) -> RenamedPath | None:
        """Look the path up in the renames stored with the version's active manifest.

        With ``from_ref``, every map between that version and ``ref`` is followed instead.

        Args:
            query: The version, the path and the direction or the version the path is from.

        Returns:
            The move, or ``None`` when git saw none.
        """
        await require(self.access, query.library, Access.READ)
        library, ref, manifest = await renames_manifest(
            self.repository, self.manifests, query.library, query.ref
        )
        if query.from_ref is not None:
            _, start = await find_version(
                self.repository, LibraryId(library), VersionRef(query.from_ref)
            )
            return await self._across(library, VersionRef(ref), manifest, start.ref, query.path)
        rename = await self.manifests.find_rename(manifest, query.path, query.direction)
        return None if rename is None else RenamedPath.from_model(library, ref, rename)

    async def _across(
        self, library: str, to: VersionRef, target: ManifestId, start: VersionRef, path: str
    ) -> RenamedPath | None:
        """Follow ``path`` of ``start`` to ``to`` along the links between them, either way.

        The library's active manifests are read in one query; then one rename lookup per
        version crossed, at most ``MAX_RENAME_HOPS``, and one lookup that the path found is an
        article of ``to``. Versions not linked (another branch, a version removed in between, a
        chain too long), a rename recorded against another version than the link, and a path
        ``to`` does not have (renamed, then dropped) give ``None``: the answer is never a path
        of another version.

        Args:
            library: The library ID.
            to: The version the path is wanted in.
            target: The active manifest of ``to``.
            start: The version the path is from.
            path: The path in ``start``.

        Returns:
            The move from ``start`` to ``to``, or ``None`` when the path did not move.
        """
        if start == to:
            return None
        active = {
            m.ref: m
            for m in await self.manifests.list_live(LibraryId(library))
            if m.state is ManifestState.ACTIVE
        }
        hops = chain(active, newer=to, older=start)
        direction = RenameDirection.FORWARD
        if hops is None:
            hops = chain(active, newer=start, older=to)
            direction = RenameDirection.BACK
        if hops is None:
            return None
        if direction is RenameDirection.FORWARD:
            hops.reverse()  # oldest first: the path moves forward through each newer map
        at, similarity = path, MAX_SIMILARITY
        for manifest in hops:
            rename = await self.manifests.find_rename(manifest.id, at, direction)
            if rename is None:
                continue  # nothing moved at this hop
            if rename.from_ref != manifest.renamed_from:
                return None  # stored before the link was checked: the chain is broken
            at = rename.new_path if direction is RenameDirection.FORWARD else rename.old_path
            similarity = min(similarity, rename.similarity)
        if at == path or at not in await self.titles.titles(target, [at]):
            return None  # did not move, or moved and then dropped: not a path of ``to``
        return RenamedPath(
            library=library,
            ref=str(to),
            from_ref=str(start),
            old_path=path,
            new_path=at,
            similarity=similarity,
        )
