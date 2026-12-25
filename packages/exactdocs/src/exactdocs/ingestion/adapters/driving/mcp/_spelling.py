"""Two spellings of one ref, and of one repository."""

from collections.abc import Awaitable, Callable
from urllib.parse import urlsplit

from exactdocs.ingestion.errors import InvalidRepositoryUrlError, UnknownRefError
from exactdocs.ingestion.models import RepositoryUrl


async def respelling[T](ref: str | None, call: Callable[[str | None], Awaitable[T]]) -> T:
    """Call with ``ref``; a ref the remote does not have is tried again without or with a ``v``.

    Args:
        ref: The ref asked for.
        call: Adds the library or the version.

    Returns:
        What the call returns.

    Raises:
        UnknownRefError: Neither spelling names a ref.
    """
    try:
        return await call(ref)
    except UnknownRefError:
        other = _other_spelling(ref)
        if other is None:
            raise
        return await call(other)


def _other_spelling(ref: str | None) -> str | None:
    """The ref without its leading ``v`` before a digit, or with one (#606).

    Args:
        ref: A ref.

    Returns:
        The other spelling; ``None`` when ``ref`` has no version number to respell.
    """
    if not ref or not (ref[0].isdigit() or (len(ref) > 1 and ref[0] in "vV" and ref[1].isdigit())):
        return None
    return f"v{ref}" if ref[0].isdigit() else ref[1:]


def repository_key(url: str) -> tuple[str, str]:
    """Key a repository URL by its host and path, so two spellings of one repository match.

    Args:
        url: A repository URL.

    Returns:
        The lower-case host and path, without a trailing ``/`` or ``.git``.
    """
    try:
        host = RepositoryUrl.parse(url).hostname
    except InvalidRepositoryUrlError:
        return "", url
    path = urlsplit(url).path if "://" in url else url.partition(":")[2]  # user@host:path
    return host, "/" + path.lower().strip("/").removesuffix(".git")
