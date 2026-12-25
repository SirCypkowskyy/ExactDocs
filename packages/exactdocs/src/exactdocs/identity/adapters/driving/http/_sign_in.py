"""The routes that need no session: setup, sign-in and sign-out, and the CLI's login."""

from fastapi import APIRouter, Request, Response

from exactdocs.identity.adapters.driving.http._callers import access_assertion, client_address
from exactdocs.identity.constants import COOKIE_ATTRS, LOGIN_FOR_TOKEN_DESCRIPTION, SESSION_COOKIE
from exactdocs.identity.constants._http import _THROTTLED
from exactdocs.identity.dtos import (
    AccountSummary,
    AuthenticateQuery,
    CreateFirstAdminCommand,
    LoginForTokenCommand,
    SessionState,
    TokenGrant,
)
from exactdocs.identity.ports.driving import (
    CreateFirstAdmin,
    GetSessionState,
    LoginForToken,
    SignIn,
    SignOut,
)


def build_router(
    *,
    create_first_admin: CreateFirstAdmin,
    sign_in: SignIn,
    sign_out: SignOut,
    get_session_state: GetSessionState,
    login_for_token: LoginForToken,
    secure_cookies: bool,
) -> APIRouter:
    """Expose the routes that need no session: ``/setup``, ``/session`` and ``/tokens/login``.

    ``/session`` signs in, reports the state and signs out; ``/tokens/login`` trades credentials
    for an API token (the CLI's login).

    ``secure_cookies`` forces the ``Secure`` attribute; without it the cookie is ``Secure``
    whenever the request came in over HTTPS. The cookie is HttpOnly (script never reads it) and
    SameSite=Lax (not sent on cross-site POST/DELETE; Origin is checked too). Its ``max_age`` is
    the 30-day absolute limit; the 7-day idle expiry is enforced on the server only, so the browser
    may keep a cookie the server already rejects.

    Args:
        create_first_admin: The driving port that creates the first admin.
        sign_in: The driving port that starts a session.
        sign_out: The driving port that ends a session.
        get_session_state: The driving port that reports the session state.
        login_for_token: The driving port that trades credentials for a token.
        secure_cookies: Whether the session cookie is always ``Secure``.

    Returns:
        The router.
    """
    router = APIRouter(tags=["identity"])

    def secure(request: Request) -> bool:
        """Whether the session cookie of this request gets the ``Secure`` attribute.

        Args:
            request: The HTTP request.

        Returns:
            ``True`` when forced, or when the request came over HTTPS.
        """
        return secure_cookies or request.url.scheme == "https"

    @router.post("/setup", status_code=201)
    async def setup(command: CreateFirstAdminCommand) -> AccountSummary:
        """Create the first admin account. Refused (409) once any account exists.

        Args:
            command: The first admin's username and password.

        Returns:
            The new account.
        """
        return await create_first_admin(command)

    @router.get("/session")
    async def get_session(request: Request, response: Response) -> SessionState:
        """Tell whether setup is due, nobody is signed in, or who is.

        Args:
            request: The HTTP request, for its session cookie and its Cloudflare Access token.
            response: The HTTP response, to forbid caching it.

        Returns:
            The setup and sign-in state.
        """
        response.headers["Cache-Control"] = "no-store"
        return await get_session_state(
            request.cookies.get(SESSION_COOKIE), access_assertion(request)
        )

    @router.post(
        "/tokens/login",
        status_code=201,
        responses=_THROTTLED,
        description=LOGIN_FOR_TOKEN_DESCRIPTION,
    )
    async def login(
        command: LoginForTokenCommand, request: Request, response: Response
    ) -> TokenGrant:
        """Exchange a username and password for a new API token (what ``exactdocs login`` does).

        Args:
            command: The credentials and the new token's name and expiry.
            request: The HTTP request, for the client address.
            response: The HTTP response, to forbid caching it.

        Returns:
            The new token, with its secret.
        """
        response.headers["Cache-Control"] = "no-store"  # the one time the secret is shown
        return await login_for_token(command, client=client_address(request))

    @router.post("/session", status_code=201, responses=_THROTTLED)
    async def create_session(
        query: AuthenticateQuery, request: Request, response: Response
    ) -> SessionState:
        """Sign in: check the username and password and set the session cookie.

        Args:
            query: The username and password.
            request: The HTTP request, for the current session and the client address.
            response: The HTTP response, for the cookie.

        Returns:
            The signed-in state and account.
        """
        grant = await sign_in(
            query, request.cookies.get(SESSION_COOKIE), client=client_address(request)
        )
        response.set_cookie(
            SESSION_COOKIE,
            grant.token.get_secret_value(),
            max_age=grant.max_age,
            secure=secure(request),
            **COOKIE_ATTRS,
        )
        response.headers["Cache-Control"] = "no-store"
        return SessionState(state="signed_in", account=grant.account, source="session")

    @router.delete("/session", status_code=204)
    async def delete_session(request: Request, response: Response) -> None:
        """Sign out: end the session and clear its cookie. Signing out twice is not an error.

        Args:
            request: The HTTP request, for its session cookie.
            response: The HTTP response, to clear the cookie.
        """
        if token := request.cookies.get(SESSION_COOKIE):
            await sign_out(token)
        response.delete_cookie(SESSION_COOKIE, secure=secure(request), **COOKIE_ATTRS)

    return router
