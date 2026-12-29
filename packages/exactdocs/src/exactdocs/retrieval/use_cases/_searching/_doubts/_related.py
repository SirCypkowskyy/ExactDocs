"""The other libraries imported from a library's repository (#1199)."""

from exactdocs.retrieval.constants._doubts import MAX_RELATED_LIBRARIES
from exactdocs.retrieval.models import SearchableVersion
from exactdocs.retrieval.ports.driven import AccessPolicy, DefaultVersions


async def related_libraries(
    defaults: DefaultVersions, access: AccessPolicy, version: SearchableVersion
) -> list[str]:
    """Name the libraries that import other parts of the same repository.

    Args:
        defaults: Every library's default version, one catalog read (as ``search_all_docs``).
        access: Decides which of them the caller may read.
        version: The version searched.

    Returns:
        Their IDs, sorted, at most ``MAX_RELATED_LIBRARIES``; only those the caller may read.
    """
    source = _repository(version.repository_url)
    others = [
        v.library
        for v in await defaults.all()
        if v.library != version.library and _repository(v.repository_url) == source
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
