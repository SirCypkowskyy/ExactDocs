"""Find the version a reader's ref names, forgiving only a leading ``v`` (#605)."""

from exactdocs.retrieval.errors import VersionNotIndexedError
from exactdocs.retrieval.models import SearchableVersion
from exactdocs.retrieval.ports.driven import LibraryVersions, SearchableVersions
from exactdocs_kernel import respelled, respelled_note


async def asked_version(
    versions: SearchableVersions,
    known: LibraryVersions | None,
    library: str,
    ref: str | None,
) -> tuple[SearchableVersion, list[str]]:
    """Find the version a reader's ref names, forgiving only a leading ``v`` (#605).

    Exactly ``ref`` (the default version without one) when it has an index; else the one
    imported version ``ref`` names but for a leading ``v`` or ``V``, with a note saying so. Never
    another version: a ref that names none is an error naming the library's versions.

    Args:
        versions: Resolves an exact ref to the manifest a search reads.
        known: The library's imported versions; without it only the exact ref is found and the
            error names no versions.
        library: The library ID, any letter case.
        ref: The ref as asked; ``None`` for the default version.

    Returns:
        The version and the notes on how the ref was read (none when as given).

    Raises:
        VersionNotIndexedError: No version has the ref or its other spelling, or it has no index.
    """
    version = await versions.find(library, ref)
    if version is not None:
        return version, []
    if ref is None:
        raise VersionNotIndexedError(library, "(default version)")
    imported = None if known is None else await known.of(library)
    if imported is None:
        raise VersionNotIndexedError(library, ref)
    other = respelled(ref, imported.versions)
    if other is not None and (version := await versions.find(library, other)) is not None:
        return version, [respelled_note(ref, other)]
    raise VersionNotIndexedError(library, ref, versions=imported.versions, default=imported.default)
