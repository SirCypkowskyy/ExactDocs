"""The library-role check every use case that reads or changes one library makes first."""

from exactdocs.ingestion.errors import LibraryAccessDeniedError, UnknownLibraryError
from exactdocs.ingestion.models import Access
from exactdocs.ingestion.ports.driven import AccessPolicy


async def require_role(access: AccessPolicy, library: str, needed: Access) -> None:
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
