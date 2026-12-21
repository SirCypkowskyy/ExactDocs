"""The list filters a library passes, and when it was last imported as sortable text."""

from datetime import UTC

from exactdocs.catalog.dtos import ListLibrariesQuery
from exactdocs.catalog.models import Library


def last_imported(library: Library) -> str:
    """Return when a library was last imported as sortable text.

    Args:
        library: The library.

    Returns:
        An ISO 8601 UTC timestamp; empty while no version is imported (it sorts first).
    """
    latest = max((v.imported_at for v in library.versions), default=None)
    return "" if latest is None else latest.astimezone(UTC).isoformat()


def library_matches(library: Library, query: ListLibrariesQuery) -> bool:
    """Tell whether a library passes the list's text, version and date filters.

    Args:
        library: The library.
        query: The filters.

    Returns:
        Whether it matches every filter that is set.
    """
    if query.q:
        needle = query.q.lower()
        if not any(
            needle in text.lower()
            for text in (library.id.value, library.title, library.description)
        ):
            return False
    if query.has_versions is not None and bool(library.versions) is not query.has_versions:
        return False
    latest = max((v.imported_at for v in library.versions), default=None)
    if query.updated_after is not None and (latest is None or latest < query.updated_after):
        return False
    return not (
        query.updated_before is not None and (latest is None or latest >= query.updated_before)
    )
