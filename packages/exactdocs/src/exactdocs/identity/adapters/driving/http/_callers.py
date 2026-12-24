"""Who is calling: the dependencies that name the account of a request, or refuse it."""

from collections.abc import Awaitable, Callable
from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import APIKeyCookie, HTTPAuthorizationCredentials, HTTPBearer

from exactdocs.identity.constants import ACCESS_ASSERTION_HEADER, ACCESS_COOKIE, SESSION_COOKIE
from exactdocs.identity.dtos import AccountSummary
from exactdocs.identity.errors import InvalidTokenError, NotAnOperatorError, NotSignedInError
from exactdocs.identity.models import Role
from exactdocs.identity.ports.driving import IdentifyAccessCaller, IdentifyCaller, IdentifyToken

# `auto_error=False`: a missing cookie reaches `IdentifyCaller`, which raises the API's own 401.
_session_cookie = APIKeyCookie(
    name=SESSION_COOKIE,
    scheme_name="SessionCookie",
    description="The HttpOnly cookie set by `POST /api/v1/session`.",
    auto_error=False,
)

# Only documents the scheme in OpenAPI; `current_caller` reads the raw header itself, so that
# `Authorization: Bearer ` (empty) or any odd value is still refused rather than skipped.
_api_token = HTTPBearer(
    scheme_name="ApiToken",
    description="An API token from `POST /api/v1/tokens`: `Authorization: Bearer exd_...`.",
    auto_error=False,
)

type CurrentCaller = Callable[..., Awaitable[AccountSummary]]


def client_address(request: Request) -> str | None:
    """Return the caller's IP address, for the sign-in throttle.

    Behind a reverse proxy this is already the address the proxy reports: ``exactdocs serve``
    runs uvicorn with its proxy headers on, which takes ``X-Forwarded-For`` from the proxies
    in ``EXACTDOCS_FORWARDED_ALLOW_IPS`` only (anyone else cannot choose their own address).

    Args:
        request: The HTTP request.

    Returns:
        The client's IP address, or ``None`` when the transport reports none.
    """
    return request.client.host if request.client else None


def access_assertion(request: Request) -> str | None:
    """Return the request's Cloudflare Access token: its header, else its cookie.

    Only a configured Access verifier trusts it (``IdentifyAccessCaller``); anyone can send one.

    Args:
        request: The HTTP request.

    Returns:
        The token, or ``None`` when the request carries none.
    """
    return request.headers.get(ACCESS_ASSERTION_HEADER) or request.cookies.get(ACCESS_COOKIE)


def build_session_caller(
    *, identify_caller: IdentifyCaller, identify_access: IdentifyAccessCaller | None = None
) -> CurrentCaller:
    """Return the dependency that accepts a browser's sign-in only (401 otherwise).

    The session cookie; without a live one, the Cloudflare Access token of the request (a
    person who passed Access is signed in by it, with no session of ExactDocs).

    Args:
        identify_caller: The driving port that resolves a session token.
        identify_access: The driving port that resolves a Cloudflare Access token.

    Returns:
        The dependency.
    """

    async def session_caller(
        request: Request,
        session_token: Annotated[str | None, Depends(_session_cookie)] = None,
    ) -> AccountSummary:
        """Resolve the request's session cookie, or else its Access token, to its account.

        Args:
            request: The HTTP request, for its Cloudflare Access token.
            session_token: The session cookie, if the request carried one.

        Returns:
            The signed-in account.

        Raises:
            NotSignedInError: Neither signs anyone in.
        """
        try:
            return await identify_caller(session_token)
        except NotSignedInError:
            assertion = access_assertion(request)
            if identify_access is None or not assertion:
                raise
            return await identify_access(assertion)

    return session_caller


def build_current_caller(
    *,
    identify_caller: IdentifyCaller,
    identify_token: IdentifyToken,
    identify_access: IdentifyAccessCaller | None = None,
) -> CurrentCaller:
    """Return the FastAPI dependency that answers "who is calling?" (401 when nobody is).

    Depend on it to require a caller (``Depends(current_caller)``); a route that needs the
    account takes ``caller: Annotated[AccountSummary, Depends(current_caller)]``. It is the one
    place that learns how a request proves who it is: an API token in ``Authorization: Bearer``,
    or else the session cookie, or else the Cloudflare Access token. A bearer token that is wrong
    is refused outright, never quietly replaced by a cookie or an Access token that happens to be
    there.

    Args:
        identify_caller: The driving port that resolves a session token.
        identify_token: The driving port that resolves an API token.
        identify_access: The driving port that resolves a Cloudflare Access token.

    Returns:
        The dependency.
    """
    session_caller = build_session_caller(
        identify_caller=identify_caller, identify_access=identify_access
    )

    async def current_caller(
        request: Request,
        _documented: Annotated[HTTPAuthorizationCredentials | None, Depends(_api_token)] = None,
        session_token: Annotated[str | None, Depends(_session_cookie)] = None,
    ) -> AccountSummary:
        """Resolve the request's bearer token, or else its session cookie, to its account.

        Args:
            request: The HTTP request, for its ``Authorization`` header.
            _documented: The bearer credentials; only there to document the scheme in OpenAPI.
            session_token: The session cookie, if the request carried one.

        Returns:
            The calling account.

        Raises:
            InvalidTokenError: The ``Authorization`` header is not a bearer token.
        """
        authorization = request.headers.get("authorization")
        if authorization is not None:
            scheme, _, credentials = authorization.partition(" ")
            if scheme.lower() != "bearer":
                raise InvalidTokenError
            return await identify_token(credentials.strip())
        return await session_caller(request, session_token)

    return current_caller


def build_operator(*, caller: CurrentCaller, action: str) -> Callable[..., Awaitable[None]]:
    """Return the dependency that lets only an ``admin`` through (403 for anyone else).

    Args:
        caller: Who may call at all: the session caller, or the session-or-token one.
        action: What only an admin does, for the 403's message.

    Returns:
        The dependency.
    """

    async def operator(account: Annotated[AccountSummary, Depends(caller)]) -> None:
        """Let only an operator through.

        Args:
            account: The calling account.

        Raises:
            NotAnOperatorError: The account is not an ``admin``.
        """
        if account.role is not Role.ADMIN:
            raise NotAnOperatorError(action)

    return operator
