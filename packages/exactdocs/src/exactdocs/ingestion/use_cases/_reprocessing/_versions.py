"""A library's versions, as plain data a durable step can store."""

from exactdocs.ingestion.models import ImportedRef
from exactdocs.ingestion.ports.driven import LibrarySources


async def library_versions(sources: LibrarySources, library: str) -> tuple[ImportedRef, ...]:
    """Read a library's versions, as plain data a durable step can store.

    Args:
        sources: Where a library's versions are read.
        library: The library ID.

    Returns:
        The versions.
    """
    return tuple(await sources.imported_versions(library))
