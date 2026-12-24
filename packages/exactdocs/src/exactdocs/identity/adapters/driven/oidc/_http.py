"""``IssuerHttp``: the requests to one issuer, bounded, and the client's authentication."""

import base64
import json
import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import quote

import httpx2

from exactdocs.identity.adapters.driven.oidc._discovery import Discovery
from exactdocs.identity.constants import MAX_PROVIDER_RESPONSE_BYTES
from exactdocs.identity.constants._providers import _BAD_REQUEST, _SUCCESS, _UNAUTHORIZED
from exactdocs.identity.errors import ProviderUnavailableError
from exactdocs_kernel import redact_url

logger = logging.getLogger(__name__)


@dataclass(slots=True, kw_only=True)  # conventions: allow-mutable-dataclass -- its subclass caches
class IssuerHttp:
    """One issuer's endpoints over HTTP, as the registered client."""

    issuer: str
    """The configured issuer, compared exactly with discovery's ``issuer`` and tokens' ``iss``
    (with ``{tenantid}`` standing for the token's ``tid`` in a multi-tenant one)."""
    client_id: str
    """The client ID registered at the issuer."""
    client_secret: Callable[[], str | None] = field(repr=False)
    """Reads the client secret at each call (``None`` for a public client)."""
    client: httpx2.AsyncClient = field(repr=False)
    """The HTTP client (bootstrap's, with its timeout; tests hand in a fake issuer's)."""

    async def _token_request(
        self, discovery: Discovery, form: dict[str, str]
    ) -> tuple[int, dict[str, Any]]:
        """POST to the token endpoint with the client's authentication.

        Args:
            discovery: The issuer's discovery document.
            form: The grant's parameters.

        Returns:
            The status and the JSON body (``400``/``401`` are returned for the caller to judge).

        Raises:
            ProviderUnavailableError: Any other status that is not a success.
        """
        headers = {"Accept": "application/json"}
        form = {**form, "client_id": self.client_id}
        if secret := self.client_secret():
            if discovery.basic_auth:
                pair = f"{quote(self.client_id, safe='')}:{quote(secret, safe='')}"
                headers["Authorization"] = f"Basic {base64.b64encode(pair.encode()).decode()}"
            else:
                form["client_secret"] = secret
        status, body = await self._request(
            "POST", discovery.token_endpoint, data=form, headers=headers
        )
        if status in _SUCCESS or status in {_BAD_REQUEST, _UNAUTHORIZED}:
            return status, body
        logger.warning("OIDC %s: token endpoint answered %s", self.issuer, status)
        raise ProviderUnavailableError

    async def _request(self, method: str, url: str, **kwargs: Any) -> tuple[int, dict[str, Any]]:  # ruff: ignore[any-type]
        """Send one request and read its JSON object.

        Args:
            method: The HTTP method.
            url: The URL.
            **kwargs: Passed on to ``httpx2.AsyncClient.request`` (form data, headers).

        Returns:
            The status and the body's JSON object (empty for an answer that is not one, unless
            the request succeeded).

        Raises:
            ProviderUnavailableError: The issuer cannot be reached, answers too much, or
                answers a success that is not a JSON object.
        """
        try:
            async with self.client.stream(
                method, url, follow_redirects=False, **kwargs
            ) as response:
                status = response.status_code
                content = await self._read_capped(response)
        except httpx2.HTTPError as error:
            # The transport's text names a proxy that failed and the host (#538); a URL in it
            # has its credentials masked.
            logger.warning(
                "OIDC %s cannot be reached (%s: %s)",
                self.issuer,
                type(error).__name__,
                redact_url(str(error)),
            )
            raise ProviderUnavailableError from None
        try:
            body = json.loads(content)
        except ValueError:
            body = None
        if not isinstance(body, dict):
            if status in _SUCCESS:
                logger.warning("OIDC %s answered something that is not JSON", self.issuer)
                raise ProviderUnavailableError
            body = {}
        return status, body

    async def _read_capped(self, response: httpx2.Response) -> bytes:
        """Read the body while it stays within ``MAX_PROVIDER_RESPONSE_BYTES``.

        The limit is checked as the body arrives (decoded, so a compressed bomb counts at its
        real size), never after it was buffered whole: the rest is not read.

        Args:
            response: The streamed response.

        Returns:
            The body.

        Raises:
            ProviderUnavailableError: The body (or its declared length) exceeds the limit.
        """
        declared = response.headers.get("content-length", "")
        content = bytearray()
        if not (declared.isdigit() and int(declared) > MAX_PROVIDER_RESPONSE_BYTES):
            async for chunk in response.aiter_bytes():
                content += chunk
                if len(content) > MAX_PROVIDER_RESPONSE_BYTES:
                    break
            else:
                return bytes(content)
        logger.warning(
            "OIDC %s answered more than %d bytes", self.issuer, MAX_PROVIDER_RESPONSE_BYTES
        )
        raise ProviderUnavailableError
