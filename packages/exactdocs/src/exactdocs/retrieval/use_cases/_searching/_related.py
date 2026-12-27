"""The other libraries imported from a library's repository (#1199)."""

from exactdocs.retrieval.constants._queries import MAX_RELATED_LIBRARIES
from exactdocs.retrieval.ports.driven import AccessPolicy, Libraries


async def related_libraries(libraries: Libraries, access: AccessPolicy, library: str) -> list[str]:
    """Name the libraries that import other parts of the same repository.

    Args:
        libraries: The catalog's libraries.
        access: Decides which of them the caller may read.
        library: The library searched, as the catalog spells it.

    Returns:
        Their IDs, sorted, at most ``MAX_RELATED_LIBRARIES``; only those the caller may read.
    """
    every = await libraries.all()
    source = next((_repository(lib.source_url) for lib in every if lib.id == library), None)
    if source is None:
        return []
    others = [
        lib.id for lib in every if lib.id != library and _repository(lib.source_url) == source
    ]
    readable = await access.readable(others) if others else frozenset()
    return sorted(i for i in others if i.lower() in readable)[:MAX_RELATED_LIBRARIES]


def _repository(url: str) -> str:
    """Spell a repository URL so that two spellings of one repository are equal.

    Args:
        url: The library's source URL.

    Returns:
        The URL casefolded, without a trailing slash or ``.git``.
    """
    return url.casefold().rstrip("/").removesuffix(".git")
