"""Which manifest's renames a request reads, and the chain of maps between two manifests."""

from collections.abc import Mapping, Sequence

from exactdocs.catalog.constants import MAX_RENAME_HOPS
from exactdocs.catalog.dtos import RenameIn
from exactdocs.catalog.errors import ArticleNotFoundError
from exactdocs.catalog.models import LibraryId, Manifest, ManifestId, VersionRef
from exactdocs.catalog.ports.driven import LibraryRepository, ManifestRepository
from exactdocs.catalog.use_cases._lookups import find_version


async def renames_manifest(
    repository: LibraryRepository, manifests: ManifestRepository, library: str, ref: str | None
) -> tuple[str, str, ManifestId]:
    """Return ``(library, ref, manifest ID)`` of the version whose renames are asked for.

    Args:
        repository: Where the library is read.
        manifests: Where the active manifest is read.
        library: The library ID, any letter case.
        ref: The exact ref; ``None`` for the default version.

    Returns:
        The library ID, the version's ref and its active manifest's ID.

    Raises:
        ArticleNotFoundError: The version has no active manifest.
    """
    found, version = await find_version(
        repository, LibraryId(library), VersionRef(ref) if ref else None
    )
    manifest = await manifests.get_active(found.id, version.ref)
    if manifest is None:
        raise ArticleNotFoundError(str(found.id), str(version.ref), None)
    return str(found.id), str(version.ref), manifest.id


def renamed_from(given: str | None, renames: Sequence[RenameIn]) -> VersionRef | None:
    """Return the version a rename map was detected against.

    Args:
        given: The version the caller named, if any.
        renames: The map; each rename names the version it came from.

    Returns:
        ``given``, else the version of the first rename, else ``None``.
    """
    if given is not None:
        return VersionRef(given)
    return VersionRef(renames[0].from_ref) if renames else None


def chain(
    active: Mapping[VersionRef, Manifest], *, newer: VersionRef, older: VersionRef
) -> list[Manifest] | None:
    """Follow the links from ``newer`` back to ``older``: the manifests whose maps are crossed.

    Each manifest names the version it follows (``Manifest.renamed_from``). The walk stops at a
    manifest without a link, at a branch (its link is itself), at a version that has no active
    manifest any more, and after ``MAX_RENAME_HOPS`` links (which also ends any cycle).

    Args:
        active: The library's active manifests, by ref.
        newer: The version the walk starts from.
        older: The version it must reach.

    Returns:
        The manifests from ``newer`` on, newest first, each linked to the next; ``None`` when
        ``older`` is not reached.
    """
    hops: list[Manifest] = []
    at = active.get(newer)
    while at is not None and len(hops) < MAX_RENAME_HOPS:
        link = at.renamed_from
        if link is None or link == at.ref:
            return None
        hops.append(at)
        if link == older:
            return hops
        at = active.get(link)
    return None
