"""Refuse a caller the role a library action needs, and resolve the default versions it reads."""

from collections.abc import Sequence

from exactdocs.retrieval.errors import (
    LibraryAccessDeniedError,
    UnknownLibraryError,
    VersionNotIndexedError,
)
from exactdocs.retrieval.models import Access, SearchableVersion
from exactdocs.retrieval.ports.driven import AccessPolicy, DefaultVersions, SearchableVersions


async def require(access: AccessPolicy, library: str, needed: Access) -> None:
    """Refuse unless the caller holds the role ``needed`` on the library.

    Args:
        access: Library roles.
        library: The library ID, any case.
        needed: The role the action needs.

    Raises:
        UnknownLibraryError: The library is hidden from this caller.
        LibraryAccessDeniedError: The caller's role on the library is lower.
    """
    if not await access.allows(library, Access.READ):
        raise UnknownLibraryError(library)
    if needed is not Access.READ and not await access.allows(library, needed):
        raise LibraryAccessDeniedError(library, needed.value)


async def default_versions(
    defaults: DefaultVersions,
    versions: SearchableVersions,
    access: AccessPolicy,
    chosen: Sequence[str],
    cap: int,
) -> tuple[dict[str, SearchableVersion], dict[str, SearchableVersion], int]:
    """Resolve the default versions a search or an answer across libraries reads.

    Args:
        defaults: Every library's default version.
        versions: Resolves a chosen library to its default version.
        access: What the caller may read (library roles and the API token's scope).
        chosen: The libraries chosen; none for every readable one.
        cap: The most readable libraries taken when none is chosen.

    Returns:
        The versions read (the chosen libraries', or the first ``cap`` readable ones), every
        readable version (the first ``cap``, and the chosen ones), by manifest, and how many
        readable libraries were left out of the latter.

    Raises:
        VersionNotIndexedError: A chosen library has no default version the caller may read.
    """
    every = await defaults.all()
    allowed = await access.readable([v.library for v in every])
    readable = [v for v in every if v.library.casefold() in allowed]
    searched = {v.manifest_id: v for v in readable[:cap]}
    omitted = len(readable) - len(searched)
    if not chosen:
        return searched, searched, omitted
    scope: dict[str, SearchableVersion] = {}
    for library in chosen:
        only = await versions.find(library, None)
        if only is None or only.library.casefold() not in allowed:
            raise VersionNotIndexedError(library, "(default version)")
        if only.manifest_id not in searched:  # beyond the cap: read, so no longer omitted
            searched[only.manifest_id] = only
            omitted -= 1
        scope[only.manifest_id] = only
    return scope, searched, omitted
