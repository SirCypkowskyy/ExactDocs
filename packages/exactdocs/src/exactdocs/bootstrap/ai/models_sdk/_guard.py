"""The request hook that keeps a profile's client on its endpoint, with its own headers only."""

import asyncio
from collections.abc import Callable
from dataclasses import dataclass, field

import httpx2

from exactdocs.bootstrap.ai.constants import AMBIENT_HEADERS
from exactdocs.bootstrap.ai.models_sdk._foreign_host import ForeignHostError


@dataclass(frozen=True, slots=True, kw_only=True)
class Guard:
    """The request hook of a profile's client: its endpoint only, its own headers only.

    It refuses another scheme, host or port (also on every redirect hop: httpx runs request hooks
    for each), drops ``OpenAI-Organization`` / ``OpenAI-Project`` that the SDK filled from the
    environment, and, for Claude on Foundry with Entra ID, signs each request with a fresh token.
    """

    origin: tuple[str, str, int | None]
    """The only scheme, host and port the profile's calls may reach."""
    own_headers: frozenset[str]
    """Header names the profile sets itself (lower case): kept even when ambient."""
    bearer: Callable[[], str] | None = field(default=None, repr=False)
    """Gives an Entra ID token for each request (the sync provider caches and refreshes it)."""

    async def __call__(self, request: httpx2.Request) -> None:
        """Refuse another endpoint; drop headers an SDK filled from the environment.

        Args:
            request: The outgoing request.

        Raises:
            ForeignHostError: The request is not for the profile's endpoint.
        """
        url = request.url
        if (url.scheme, url.host, url.port) != self.origin:
            scheme, host, _ = self.origin
            message = f"refused a call to {url.scheme}://{url.host}: this profile may only reach {scheme}://{host}"
            raise ForeignHostError(message, request=request)
        for name in AMBIENT_HEADERS - self.own_headers:
            request.headers.pop(name, None)
        if self.bearer is not None:
            token = await asyncio.to_thread(self.bearer)
            request.headers.pop("x-api-key", None)
            request.headers["authorization"] = f"Bearer {token}"
