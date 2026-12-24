"""Read a provider's bounded JSON answers and the claims in them."""

import json
import logging
from collections.abc import Mapping
from http import HTTPStatus
from typing import Any

import httpx2

from exactdocs.identity.constants import MAX_PROVIDER_RESPONSE_BYTES
from exactdocs.identity.errors import ProviderUnavailableError
from exactdocs_kernel import redact_url

logger = logging.getLogger(__name__)


async def request_json(
    client: httpx2.AsyncClient,
    method: str,
    url: str,
    **kwargs: Any,  # ruff: ignore[any-type]
) -> tuple[int, httpx2.Headers, Any]:
    """Read one bounded provider JSON response without following redirects.

    Args:
        client: Bootstrap's timeout-bound client.
        method: The HTTP method.
        url: A configured endpoint, never a URL from provider pagination.
        **kwargs: Request headers and form data.

    Returns:
        Status, headers, and the parsed JSON value (None for non-JSON error responses).

    Raises:
        ProviderUnavailableError: Network failure, oversized body, or malformed success.
    """
    try:
        async with client.stream(method, url, follow_redirects=False, **kwargs) as response:
            content = await _read_capped(response)
            status, headers = response.status_code, response.headers
    except httpx2.HTTPError as error:
        # The transport's text names a proxy that failed and the host (#538).
        host = httpx2.URL(url).host
        logger.warning(
            "%s cannot be reached (%s: %s)", host, type(error).__name__, redact_url(str(error))
        )
        raise ProviderUnavailableError from None
    try:
        return status, headers, json.loads(content)
    except ValueError:
        if status == HTTPStatus.OK:
            raise ProviderUnavailableError from None
        return status, headers, None


async def _read_capped(response: httpx2.Response) -> bytes:
    """Read a response while enforcing the shared decoded body limit.

    Args:
        response: The streamed provider response.

    Returns:
        Its bounded bytes.

    Raises:
        ProviderUnavailableError: The body is too large.
    """
    declared = response.headers.get("content-length", "")
    if declared.isdigit() and int(declared) > MAX_PROVIDER_RESPONSE_BYTES:
        raise ProviderUnavailableError
    content = bytearray()
    async for chunk in response.aiter_bytes():
        content += chunk
        if len(content) > MAX_PROVIDER_RESPONSE_BYTES:
            raise ProviderUnavailableError
    return bytes(content)


def claim(claims: Mapping[str, Any], path: str) -> object:
    """Read a literal claim name first, then a dotted nested path.

    Args:
        claims: The authenticated claims object.
        path: The configured field path.

    Returns:
        The value, or None if absent.
    """
    if path in claims:
        return claims[path]
    value: object = claims
    for part in path.split("."):
        if not isinstance(value, Mapping):
            return None
        value = value.get(part)
    return value


def text(body: Mapping[str, Any], name: str) -> str | None:
    """Read a nonempty string value.

    Args:
        body: A provider response object.
        name: The field name.

    Returns:
        The string, or None.
    """
    value = body.get(name)
    return value if isinstance(value, str) and value else None


def claim_strings(value: object) -> frozenset[str]:
    """Read a claim that holds one name or a list of names (groups, roles).

    Args:
        value: The claim's value.

    Returns:
        Its nonempty strings; empty for anything else.
    """
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, list):
        return frozenset()
    return frozenset(item for item in value if isinstance(item, str) and item)
