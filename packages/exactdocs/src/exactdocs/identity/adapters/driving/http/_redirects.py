"""Where the browser goes after a sign-in or a link through an identity provider."""

from urllib.parse import urlencode, urlsplit, urlunsplit

from fastapi.responses import RedirectResponse

from exactdocs.identity.constants import COOKIE_ATTRS, SESSION_COOKIE, SIGN_IN_PAGE
from exactdocs.identity.dtos import ExternalSignInResult
from exactdocs.identity.errors import LinkRefusedError
from exactdocs_kernel import DomainError


def refused(error: DomainError) -> RedirectResponse:
    """Send the browser back to the sign-in page, or a refused link to where it started.

    Only the code travels (never a message), so nobody can craft a link that shows the
    sign-in page saying something else.

    Args:
        error: Why the sign-in (or the link: ``LinkRefusedError``) was refused.

    Returns:
        The redirect: ``/sign-in?error=<code>``, or ``<return_to>?link_error=<code>``.
    """
    if isinstance(error, LinkRefusedError):
        location = _with_query(error.return_to, link_error=error.code)
    else:
        location = f"{SIGN_IN_PAGE}?{urlencode({'error': error.code})}"
    return no_store(RedirectResponse(location, status_code=303))


def finished(result: ExternalSignInResult, *, secure: bool) -> RedirectResponse:
    """Answer a finished sign-in (with its session cookie) or link (with ``?linked=``).

    Args:
        result: What the callback came to.
        secure: Whether the session cookie gets the ``Secure`` attribute.

    Returns:
        The redirect.
    """
    if result.session is None:
        location = _with_query(result.return_to, linked=result.linked or "")
        return no_store(RedirectResponse(location, status_code=303))
    response = no_store(RedirectResponse(result.return_to, status_code=303))
    response.set_cookie(
        SESSION_COOKIE,
        result.session.token.get_secret_value(),
        max_age=result.session.max_age,
        secure=secure,
        **COOKIE_ATTRS,
    )
    return response


def _with_query(path: str, **params: str) -> str:
    """Add query parameters to a same-origin path that may have a query already.

    Args:
        path: The path (``safe_return_to`` checked it when the link started).
        **params: The parameters to add.

    Returns:
        The path with the parameters.
    """
    parts = urlsplit(path)
    query = "&".join(q for q in (parts.query, urlencode(params)) if q)
    return urlunsplit(("", "", parts.path, query, parts.fragment))


def no_store(response: RedirectResponse) -> RedirectResponse:
    """Keep a sign-in redirect out of caches and its URL out of the next page's ``Referer``.

    Args:
        response: The redirect.

    Returns:
        The same response.
    """
    response.headers["Cache-Control"] = "no-store"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response
