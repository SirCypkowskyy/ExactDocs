"""Sign-in through an identity provider, and the providers' own icons."""

from typing import Annotated

from fastapi import APIRouter, Header, Query, Request, Response
from fastapi.responses import RedirectResponse
from pydantic import SecretStr

from exactdocs.identity.adapters.driving.http._redirects import finished, no_store, refused
from exactdocs.identity.constants import (
    ICON_CACHE_SECONDS,
    ICON_SECURITY_POLICY,
    SESSION_COOKIE,
    SIGN_IN_COOKIE,
    SIGN_IN_COOKIE_PATH,
)
from exactdocs.identity.dtos import FinishExternalSignInCommand, StartExternalSignInCommand
from exactdocs.identity.errors import UnknownSignInProviderError
from exactdocs.identity.ports.driving import (
    FinishExternalSignIn,
    GetProviderIcon,
    StartExternalSignIn,
)
from exactdocs_kernel import DomainError


def build_external_sign_in_router(
    *,
    start_external_sign_in: StartExternalSignIn,
    finish_external_sign_in: FinishExternalSignIn,
    secure_cookies: bool,
) -> APIRouter:
    """Expose ``/auth/{provider}/start`` and ``/auth/{provider}/callback``: sign-in through an IdP.

    Both are browser navigations (top-level ``GET``), never API calls: they answer with
    redirects. The start sets a short-lived HttpOnly, SameSite=Lax binding cookie on
    ``/api/v1/auth`` and sends the browser to the provider; the callback needs that cookie, so a
    callback another browser started (login CSRF) or one already used is refused. A refusal
    redirects to the sign-in page with ``?error=<code>``; a success sets the session cookie
    (exactly as a password sign-in does) and redirects to the path the sign-in was started
    for. A link started from Account settings comes back to the same callback: it sets no
    cookie and redirects to where it was started from, with ``?linked=<provider>`` or
    ``?link_error=<code>``. An unknown provider is a 404.

    Args:
        start_external_sign_in: The driving port that starts the sign-in.
        finish_external_sign_in: The driving port that finishes it.
        secure_cookies: Whether the cookies are always ``Secure``.

    Returns:
        The router.
    """
    router = APIRouter(tags=["identity"])

    def secure(request: Request) -> bool:
        """Whether this request's cookies get the ``Secure`` attribute.

        Args:
            request: The HTTP request.

        Returns:
            ``True`` when forced, or when the request came over HTTPS.
        """
        return secure_cookies or request.url.scheme == "https"

    @router.get(
        "/auth/{provider}/start",
        status_code=303,
        response_class=RedirectResponse,
        responses={303: {"description": "To the identity provider, or back to the sign-in page"}},
    )
    async def start(
        provider: str,
        request: Request,
        return_to: Annotated[str | None, Query(max_length=2048)] = None,
    ) -> RedirectResponse:
        """Start signing in through an identity provider (a browser navigation).

        Redirects to the provider with a binding cookie; when the provider cannot be reached,
        back to the sign-in page with `?error=provider_unavailable`.

        Args:
            provider: The provider's name.
            request: The HTTP request, for the scheme.
            return_to: Where to go once signed in: a path on this server (else `/`).

        Returns:
            The redirect.

        Raises:
            UnknownSignInProviderError: No provider of this name is configured (404).
        """
        try:
            begun = await start_external_sign_in(
                StartExternalSignInCommand(provider=provider, return_to=return_to)
            )
        except UnknownSignInProviderError:
            raise
        except DomainError as error:
            return refused(error)
        response = no_store(RedirectResponse(begun.redirect_url, status_code=303))
        response.set_cookie(
            SIGN_IN_COOKIE,
            begun.binding.get_secret_value(),
            max_age=begun.max_age,
            path=SIGN_IN_COOKIE_PATH,
            httponly=True,
            samesite="lax",
            secure=secure(request),
        )
        return response

    @router.get(
        "/auth/{provider}/callback",
        status_code=303,
        response_class=RedirectResponse,
        responses={
            303: {
                "description": "Signed in, or back to the sign-in page with `?error=`; after a "
                "link, back to where it started, with `?linked=` or `?link_error=`"
            }
        },
    )
    async def callback(
        provider: str,
        request: Request,
        code: Annotated[str | None, Query(max_length=4096)] = None,
        state: Annotated[str | None, Query(max_length=512)] = None,
        error: Annotated[str | None, Query(max_length=256)] = None,
    ) -> RedirectResponse:
        """Finish signing in (or linking): the identity provider sends the browser here.

        The binding cookie is cleared whatever happens. Refusals go back to the sign-in page
        with `?error=` and one of `sign_in_failed`, `sign_in_cancelled`, `not_allowed`,
        `not_linked` (the provider creates no accounts, and nobody linked this identity),
        `account_disabled`, `username_unavailable`, `provider_access_revoked` or
        `provider_unavailable`; no session is created then. A link started from Account
        settings goes back to where it started, with `?linked=<provider>` or
        `?link_error=<code>`, and leaves the session as it was.

        Args:
            provider: The provider's name.
            request: The HTTP request, for the cookies and the scheme.
            code: The authorization code.
            state: The state the sign-in was started with.
            error: The provider's error, when it did not sign the person in.

        Returns:
            The redirect.

        Raises:
            UnknownSignInProviderError: No provider of this name is configured (404).
        """
        binding = request.cookies.get(SIGN_IN_COOKIE)
        command = FinishExternalSignInCommand(
            provider=provider,
            binding=None if binding is None else SecretStr(binding),
            state=state,
            code=code,
            error=error,
        )
        try:
            result = await finish_external_sign_in(command, request.cookies.get(SESSION_COOKIE))
        except UnknownSignInProviderError:
            raise
        except DomainError as refusal:
            response = refused(refusal)
        else:
            response = finished(result, secure=secure(request))
        response.delete_cookie(
            SIGN_IN_COOKIE,
            path=SIGN_IN_COOKIE_PATH,
            httponly=True,
            samesite="lax",
            secure=secure(request),
        )
        return response

    return router


def build_provider_icon_router(*, get_provider_icon: GetProviderIcon) -> APIRouter:
    """Expose ``/auth/{provider}/icon``: a provider's own icon, for the sign-in page.

    Reachable without a caller (the sign-in page shows it to people not signed in yet).

    Args:
        get_provider_icon: The driving port that returns a provider's own icon.

    Returns:
        The router.
    """
    router = APIRouter(tags=["identity"])

    @router.get(
        "/auth/{provider}/icon",
        response_class=Response,
        responses={
            200: {
                "description": "The icon (PNG, WebP or a sanitised SVG)",
                "content": {"image/png": {}, "image/webp": {}, "image/svg+xml": {}},
            },
            304: {"description": "The browser's copy is current (`If-None-Match`)"},
        },
    )
    async def icon(
        provider: str, if_none_match: Annotated[str | None, Header(max_length=256)] = None
    ) -> Response:
        """Serve a provider's own icon, from this server (never from the provider's).

        Only for a provider with an operator's `icon_file` (its `icon_url`); a built-in icon
        (`icon`) is the web UI's own, and anything else is `no_icon` (404). The response may be
        cached: its URL carries the icon's version, which is also its ETag.

        Args:
            provider: The provider's name.
            if_none_match: The ETag of the browser's copy, if any.

        Returns:
            The icon, or 304 when the browser has it already.
        """
        found = await get_provider_icon(provider)
        etag = f'"{found.version}"'
        headers = {
            "Cache-Control": f"public, max-age={ICON_CACHE_SECONDS}",
            "ETag": etag,
            "Content-Security-Policy": ICON_SECURITY_POLICY,
            "X-Content-Type-Options": "nosniff",
            "Cross-Origin-Resource-Policy": "same-origin",
        }
        if if_none_match is not None and etag in {t.strip() for t in if_none_match.split(",")}:
            return Response(status_code=304, headers=headers)
        return Response(content=found.content, media_type=found.media_type, headers=headers)

    return router
