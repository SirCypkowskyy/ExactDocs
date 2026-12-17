"""Send authenticated REST requests and manage login sessions."""

import sys
from datetime import datetime
from typing import Any, Self

import httpx2

from exactdocs.bootstrap.cli.client._api_error import ApiError
from exactdocs.bootstrap.cli.client._error import ClientError
from exactdocs.bootstrap.cli.client._timeout import ClientTimeoutError
from exactdocs.bootstrap.cli.client._url import normalize_url
from exactdocs.bootstrap.cli.constants import (
    TIMEOUT_SECONDS,
)
from exactdocs.bootstrap.network.constants import PROXY_FAILURE_MARKERS
from exactdocs.bootstrap.network.outbound import from_environment, routed_transport


class ApiClient:
    """Async client for ``/api/v1``. Use as ``async with ApiClient(config) as api``.

    Raises ``ApiError`` for an error answer and ``ClientError`` for anything else that goes
    wrong on the way (unreachable, timeout, not an ExactDocs server). Redirects are never
    followed, so credentials cannot be passed on to another host. ``transport`` is for tests.
    """

    def __init__(
        self,
        url: str,
        token: str | None = None,
        *,
        transport: httpx2.AsyncBaseTransport | None = None,
    ) -> None:
        """Prepare the HTTP client; nothing is sent yet.

        Args:
            url: The server URL (normalized here).
            token: The API token to send as a bearer token, if any.
            transport: An HTTP transport to use instead of the network (tests).

        Raises:
            ClientError: A proxy or the CA bundle of the outbound settings is unusable.
        """
        self.url = normalize_url(url)
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        if transport is None:
            # The outbound settings (#538): HTTP(S)_PROXY, NO_PROXY and the CA bundle, or their
            # EXACTDOCS_ overrides. Loopback never goes through a proxy: a proxy must not see a
            # plain-http password or token.
            try:
                transport = routed_transport(from_environment())
            except ValueError as error:
                raise ClientError(str(error)) from None
        self._http = httpx2.AsyncClient(
            base_url=self.url,
            headers=headers,
            transport=transport,
            timeout=TIMEOUT_SECONDS,
            follow_redirects=False,
            trust_env=False,
        )

    async def __aenter__(self) -> Self:
        """Enter the client's context.

        Returns:
            This client.
        """
        return self

    async def __aexit__(self, *_: object) -> None:
        """Close the HTTP connections.

        Args:
            *_: The exception, if any (unused).
        """
        await self._http.aclose()

    async def _send(
        self,
        method: str,
        path: str,
        *,
        read_timeout: float | None = None,
        **kwargs: Any,  # ruff: ignore[any-type]
    ) -> httpx2.Response:
        """Send one request to ``/api/v1<path>``.

        Args:
            method: The HTTP method.
            path: The path under ``/api/v1``.
            read_timeout: Seconds to wait for the answer once the request is sent, for a call
                whose work grows with its input; ``TIMEOUT_SECONDS`` when None. Connecting
                and sending keep ``TIMEOUT_SECONDS``.
            **kwargs: Passed on to ``httpx2.AsyncClient.request``.

        Returns:
            The response, whatever its status.

        Raises:
            ClientTimeoutError: The server did not answer in time.
            ClientError: The server cannot be reached, or redirected the request.
        """
        waits = TIMEOUT_SECONDS if read_timeout is None else read_timeout
        try:
            response = await self._http.request(
                method,
                f"/api/v1{path}",
                timeout=httpx2.Timeout(TIMEOUT_SECONDS, read=waits),
                **kwargs,
            )
        except httpx2.TimeoutException:
            message = f"{self.url} did not answer within {waits:g} seconds"
            raise ClientTimeoutError(message) from None
        except httpx2.TransportError as exc:
            if any(marker in str(exc) for marker in PROXY_FAILURE_MARKERS):
                message = f"cannot reach {self.url}: {exc}"  # names the proxy and the host
            else:
                message = (
                    f"cannot reach {self.url} ({exc.__class__.__name__}); is the server running?"
                )
            raise ClientError(message) from None
        if response.is_redirect:
            message = f"{self.url} redirected the request; use the URL it redirects to"
            raise ClientError(message)
        return response

    def _error(self, response: httpx2.Response, body: object) -> ClientError:
        """Turn an error answer into the exception to raise.

        Args:
            response: The response.
            body: Its decoded JSON body, or ``None``.

        Returns:
            An ``ApiError`` for the API's error shape, a ``ClientError`` for anything else.
        """
        if isinstance(body, dict) and isinstance(body.get("error"), str):
            fields = tuple(
                ".".join(str(part) for part in item["loc"][1:] or item["loc"])
                for item in body.get("fields", [])
                if isinstance(item, dict) and isinstance(item.get("loc"), list)
            )
            retry_after = response.headers.get("retry-after", "")
            return ApiError(
                response.status_code,
                body["error"],
                str(body.get("detail", "")),
                fields,
                int(retry_after) if retry_after.isdecimal() else None,
            )
        message = f"{self.url} answered HTTP {response.status_code}; is it an ExactDocs server?"
        return ClientError(message)

    async def request(
        self,
        method: str,
        path: str,
        *,
        read_timeout: float | None = None,
        **kwargs: Any,  # ruff: ignore[any-type]
    ) -> Any:  # ruff: ignore[any-type]
        """Call ``/api/v1<path>``; return the decoded JSON body (``None`` for 204).

        An error answer raises ``ApiError`` (``ClientError`` when it is not the API's error
        shape), as does anything that goes wrong on the way.

        Args:
            method: The HTTP method.
            path: The path under ``/api/v1``.
            read_timeout: Seconds to wait for the answer; ``TIMEOUT_SECONDS`` when None.
            **kwargs: Passed on to ``httpx2.AsyncClient.request`` (e.g. ``json``, ``params``).

        Returns:
            The decoded JSON body, or ``None`` for 204.
        """
        response = await self._send(method, path, read_timeout=read_timeout, **kwargs)
        if response.status_code == httpx2.codes.NO_CONTENT:
            return None
        try:
            body = response.json()
        except ValueError:
            body = None
        if response.is_success and body is not None:
            return body
        raise self._error(response, body)

    async def request_text(self, method: str, path: str, **kwargs: Any) -> str:  # ruff: ignore[any-type]
        """Call ``/api/v1<path>``; return a ``text/*`` success body (errors are JSON as usual).

        Args:
            method: The HTTP method.
            path: The path under ``/api/v1``.
            **kwargs: Passed on to ``httpx2.AsyncClient.request``.

        Returns:
            The body's text.

        Raises:
            ClientError: A success answer is not text. An error answer raises ``ApiError`` as
                ``request`` does.
        """
        response = await self._send(method, path, **kwargs)
        content_type = response.headers.get("content-type", "")
        if response.is_success and content_type.startswith("text/"):
            return response.text
        if response.is_success:
            message = f"{self.url} answered HTTP {response.status_code}; expected a text body"
            raise ClientError(message + " (is it an older ExactDocs server?)")
        try:
            body = response.json()
        except ValueError:
            body = None
        raise self._error(response, body)

    async def login(
        self,
        username: str,
        password: str,
        name: str,
        expires_at: datetime | None = None,
        *,
        library_ids: list[str] | None = None,
    ) -> dict[str, Any]:
        """Exchange credentials for a new named API token (``POST /tokens/login``).

        Args:
            username: The account's username.
            password: Its password.
            name: The new token's name.
            expires_at: When the token expires; never when ``None``.
            library_ids: Selected libraries; ``None`` leaves user access unrestricted.

        Returns:
            The decoded ``TokenGrant``, with the secret.
        """
        body: dict[str, Any] = {"username": username, "password": password, "name": name}
        if library_ids is not None:
            body["library_ids"] = library_ids
        if expires_at is not None:
            body["expires_at"] = expires_at.isoformat()
        return await self.request("POST", "/tokens/login", json=body)

    async def check_token(self) -> None:
        """Raise ``ApiError`` unless the token this client holds is accepted."""
        await self.request("GET", "/libraries")

    async def sign_in(self, username: str, password: str) -> None:
        """Start a browser-style session (``POST /session``); the client keeps its cookie.

        What a token cannot do (manage tokens, set a repository credential) needs a session.

        Args:
            username: The account's username.
            password: Its password.
        """
        await self.request("POST", "/session", json={"username": username, "password": password})

    async def sign_out(self) -> None:
        """End the session (``DELETE /session``); a failure is a warning, not an error."""
        try:
            await self.request("DELETE", "/session")
        except ClientError:
            sys.stderr.write(
                "exactdocs: warning: could not end the session; it expires on its own\n"
            )
