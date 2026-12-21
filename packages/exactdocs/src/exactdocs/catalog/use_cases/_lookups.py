"""What most use cases do first: check the caller's role, and find the version a ref names."""

from exactdocs.catalog.errors import (
    LibraryAccessDeniedError,
    LibraryNotFoundError,
    VersionNotFoundError,
)
from exactdocs.catalog.models import Access, Library, LibraryId, Version, VersionRef
from exactdocs.catalog.ports.driven import AccessPolicy, LibraryRepository
from exactdocs_kernel import respelled_note


async def find_version(
    repository: LibraryRepository, library_id: LibraryId, ref: VersionRef | None
) -> tuple[Library, Version]:
    """Find the version a ref names (the default one without a ref); never any other version.

    The exact lookup of ``read_version``: a stored ref (the active manifest, renames, removal)
    is never read as another spelling. Its errors are ``read_version``'s.

    Args:
        repository: Where the library is read.
        library_id: The library.
        ref: The ref, or a short commit SHA; None for the default version.

    Returns:
        The library and the version.
    """
    library, version, _ = await read_version(repository, library_id, ref, respell=False)
    return library, version


async def read_version(
    repository: LibraryRepository,
    library_id: LibraryId,
    ref: VersionRef | None,
    *,
    respell: bool = True,
) -> tuple[Library, Version, list[str]]:
    """Find the version a reader's ref names, forgiving only a leading ``v`` (#605).

    Exactly ``ref`` (or the commit a short SHA names; the default version without a ref), else,
    when ``respell``, the one version ``ref`` names but for a leading ``v`` or ``V``, with a note
    saying so. Only reader-facing use cases respell; lookups of a stored ref stay exact.

    Args:
        repository: Where the library is read.
        library_id: The library.
        ref: The ref, or a short commit SHA; None for the default version.
        respell: Whether a ref may name a version spelled with or without a leading ``v``.

    Returns:
        The library, the version and the notes on how the ref was read (none when as given).

    Raises:
        LibraryNotFoundError: The library is not in the catalog.
        VersionNotFoundError: The ref names no version, or the library has none; it names the
            library's versions, newest first, and its default.
    """
    library = await repository.get(library_id)
    if library is None:
        raise LibraryNotFoundError(str(library_id))
    if ref is None:
        version = library.default_version()
    else:
        version = library.find_version(ref)
        if version is None and respell and (other := library.respelled_version(ref)) is not None:
            return library, other, [respelled_note(ref.value, other.ref.value)]
    if version is None:
        default = library.default_version()
        raise VersionNotFoundError(
            str(library.id),
            None if ref is None else str(ref),
            versions=[str(v.ref) for v in library.newest_first()],
            default=None if default is None else str(default.ref),
        )
    return library, version, []


async def require(access: AccessPolicy, library: str, needed: Access) -> None:
    """Refuse unless the caller holds the role ``needed`` on the library.

    Args:
        access: Library roles.
        library: The library ID, any case.
        needed: The role the action needs.

    Raises:
        LibraryNotFoundError: The library is hidden from this caller.
        LibraryAccessDeniedError: The caller's role on the library is lower.
    """
    if not await access.allows(library, Access.READ):
        raise LibraryNotFoundError(library)
    if needed is not Access.READ and not await access.allows(library, needed):
        raise LibraryAccessDeniedError(library, needed.value)
