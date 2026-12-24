"""Check an agent's source: its URL, its host and the addresses the host resolves to."""

import asyncio
import re
import socket
from collections.abc import Awaitable, Callable, Collection, Sequence
from urllib.parse import urlsplit

from exactdocs.ingestion.adapters.driving.mcp._source import Source
from exactdocs.ingestion.constants._mcp import _SHORTHAND, HTTPS_PORT, SHORTHAND_HOST
from exactdocs.ingestion.errors import (
    InvalidRepositoryUrlError,
    SourceNotAllowedError,
    SourceProblem,
)
from exactdocs.ingestion.models import RepositoryUrl
from exactdocs_kernel import LIBRARY_ID_PATTERN, is_public_address

type ResolveHost = Callable[[str], Awaitable[Sequence[str]]]
"""Resolves a host name to its IP addresses."""


def parse_source(text: str, *, hosts: Collection[str]) -> Source:
    """Read an ``add_docs`` source; refuse every URL an agent may not import from.

    Args:
        text: The source as the agent sent it.
        hosts: The lower-case hosts imports over MCP may use.

    Returns:
        The URL and its proposed ID, a library ID, or a name.

    Raises:
        SourceNotAllowedError: A library ID that is not ``/owner/repo``.
    """
    source = text.strip()
    if source.startswith("/") and "://" not in source:
        if not re.fullmatch(LIBRARY_ID_PATTERN, source):
            raise SourceNotAllowedError(SourceProblem.LIBRARY_ID)
        return Source(library=source)
    if _SHORTHAND.fullmatch(source):
        return _allowed_url(f"https://{SHORTHAND_HOST}/{source}", hosts)
    if not any(c in source for c in "/:@"):
        return Source(name=source)
    return _allowed_url(source, hosts)


def _allowed_url(url: str, hosts: Collection[str]) -> Source:
    """Check a URL an agent sent: ``https://``, no credentials or port, an allowed host.

    Args:
        url: The URL, trimmed.
        hosts: The lower-case hosts imports over MCP may use.

    Returns:
        The URL and the library ID it proposes.

    Raises:
        SourceNotAllowedError: Anything else, or a URL ``POST /libraries`` would refuse.
    """
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError:
        raise SourceNotAllowedError(SourceProblem.MALFORMED) from None
    problem = None
    if parts.scheme.lower() != "https":
        problem = SourceProblem.SCHEME
    elif "@" in parts.netloc:
        problem = SourceProblem.CREDENTIALS
    elif port not in {None, HTTPS_PORT}:
        problem = SourceProblem.PORT
    elif (parts.hostname or "").lower() not in hosts:
        problem = SourceProblem.HOST
    if problem is not None:
        raise SourceNotAllowedError(problem)
    try:
        repository = RepositoryUrl.parse(url)
    except InvalidRepositoryUrlError as exc:
        raise SourceNotAllowedError(exc.problem) from None
    return Source(url=repository.url, library=str(repository.library_id))


async def check_addresses(host: str, resolve: ResolveHost) -> None:
    """Refuse a host unless every address its name resolves to now is public.

    Args:
        host: The host name.
        resolve: Resolves it.

    Raises:
        SourceNotAllowedError: It does not resolve, or an address is loopback, private,
            link-local (the metadata endpoints) or otherwise not public.
    """
    try:
        addresses = await resolve(host)
    except OSError:
        raise SourceNotAllowedError(SourceProblem.UNRESOLVED) from None
    if not addresses or not all(is_public_address(a) for a in addresses):
        raise SourceNotAllowedError(SourceProblem.PRIVATE)


async def resolve_addresses(host: str) -> list[str]:
    """Resolve a host name with the system resolver, as git will a moment later.

    Args:
        host: The host name.

    Returns:
        Every address it resolves to for HTTPS.
    """
    infos = await asyncio.get_running_loop().getaddrinfo(host, HTTPS_PORT, type=socket.SOCK_STREAM)
    return [str(info[4][0]) for info in infos]
