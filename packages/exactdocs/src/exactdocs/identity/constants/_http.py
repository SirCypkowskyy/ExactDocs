"""Constants of the identity REST routes: cookies, throttled responses and OpenAPI texts."""

from typing import Final, Literal, TypedDict

from exactdocs.identity.constants._dtos import NEW_PASSWORD_DESCRIPTION
from exactdocs.identity.constants._use_cases import MAX_TOKENS_PER_ACCOUNT

SESSION_COOKIE: Final[str] = "exactdocs_session"
"""Name of the web session cookie."""
ACCESS_ASSERTION_HEADER: Final[str] = "cf-access-jwt-assertion"
"""The header Cloudflare Access adds to every request it lets through: the signed application token.
"""
ACCESS_COOKIE: Final[str] = "CF_Authorization"
"""The cookie Cloudflare Access sets in the browser, holding the same application token."""
SIGN_IN_COOKIE: Final[str] = "exactdocs_sign_in"
"""Name of the cookie that binds an external sign-in attempt to the browser that started it."""
SIGN_IN_COOKIE_PATH: Final[str] = "/api/v1/auth"
"""The binding cookie is only sent to the external sign-in routes (start and callback)."""
SIGN_IN_PAGE: Final[str] = "/sign-in"
"""The web UI's sign-in page: a refused external sign-in comes back here with ``?error=<code>``."""
ACCOUNT_PAGE: Final[str] = "/account"
"""The web UI's Account settings: where a link to a provider returns when it names no other path
(``?linked=<provider>``, or ``?link_error=<code>`` when it is refused)."""
ICON_PATH: Final[str] = "/api/v1/auth/{name}/icon"
"""Where ExactDocs serves a provider's own icon (its ``icon_url``, with ``?v=<version>``)."""
ICON_CACHE_SECONDS: Final[int] = 86_400
"""How long a browser may keep a provider's icon (its URL changes with the icon anyway)."""
ICON_SECURITY_POLICY: Final[str] = "default-src 'none'; style-src 'unsafe-inline'; sandbox"
"""The ``Content-Security-Policy`` of a served icon: an SVG opened on its own runs nothing and
loads nothing (it is sanitised already; this is the second line)."""
LINK_PROVIDER_DESCRIPTION: Final[str] = (
    "Start linking an identity of this provider to the signed-in account. Answers "
    "`redirect_url`, where the browser goes next (the provider's sign-in), and sets the "
    "`exactdocs_sign_in` binding cookie, exactly as `GET /auth/{provider}/start` does; the "
    "attempt is also bound to this session. The provider then comes back to "
    "`GET /auth/{provider}/callback`, which links the identity to this account (no new session) "
    "and redirects to `return_to` with `?linked=<provider>`, or `?link_error=<code>`: "
    "`identity_linked_elsewhere`, `provider_linked`, `not_allowed`, `sign_in_failed`, "
    "`sign_in_cancelled`, `unauthenticated` (the session ended meanwhile) or "
    "`provider_unavailable`. Refused at once with `provider_linked` (409) when the account has "
    "an identity of the provider already, `unknown_provider` (404) for a provider not "
    "configured, and `provider_unavailable` (429) when it cannot be reached. Needs a session "
    "cookie (401 otherwise, an API token included)."
)
"""OpenAPI description of ``POST /account/providers/{provider}/link``."""
UNLINK_PROVIDER_DESCRIPTION: Final[str] = (
    "Unlink the signed-in account's identity of this provider: it no longer signs the account in. "
    "Answers the account's providers as `GET /account/providers` does. Refused with "
    "`last_sign_in_method` (409) for the provider an account without a password was created "
    "through (its role, groups and access follow it, and it is the account's way in), and with "
    "`provider_not_linked` (404) when the account has no identity of this provider. Needs a "
    "session cookie."
)
"""OpenAPI description of ``DELETE /account/providers/{provider}``."""
COOKIE_PATH: Final[str] = "/api"
"""Only `/api` needs the cookie (the UI itself is static), so the browser never sends it to `/mcp`.
"""
USERS_DESCRIPTION: Final[str] = (
    "Operators only (`admin`): any other signed-in account is refused with `forbidden` (403). "
    "Needs a signed-in session; an API token is refused (401), so a leaked token cannot create "
    "accounts. There is no self-signup: accounts are created here, by `exactdocs user create` "
    "or, for the first admin, by the setup."
)
"""OpenAPI description shared by the ``/users`` routes."""
CHANGE_PASSWORD_DESCRIPTION: Final[str] = (
    "Change the signed-in account's own password: give the current one and the new one "
    f"({NEW_PASSWORD_DESCRIPTION[:-1]}, as at setup). The current password is checked like a "
    "sign-in and counts against the same throttle: a wrong one is refused with `wrong_password` "
    "(403), and after too many failures from the address or for the username the change is "
    "refused unchecked with `rate_limited` (429, `Retry-After`). An account that signs in "
    "through an identity provider has no password (`has_password` is `false` in "
    "`GET /api/v1/session`) and is refused with `external_account` (409). On success (204) every "
    "other session of the account ends, this one stays signed in; API tokens keep working. The "
    "addresses that signed in with the old password lose their remembered sign-in, as after an "
    "operator's reset. Needs a signed-in session; an API token is refused (401)."
)
"""OpenAPI description of ``PUT /account/password``, built from the length limits."""
CREATE_TOKEN_DESCRIPTION: Final[str] = (
    "Create an API token for the signed-in account. The secret is in this response only. "
    f"An account holds at most {MAX_TOKENS_PER_ACCOUNT} tokens; one more is refused with "
    "`too_many_tokens` (409) until one is revoked."
)
"""OpenAPI description of ``POST /tokens``, built from the token cap so it cannot drift."""
LOGIN_FOR_TOKEN_DESCRIPTION: Final[str] = (
    "Exchange a username and password for a new API token (what `exactdocs login` does). "
    f"An account holds at most {MAX_TOKENS_PER_ACCOUNT} tokens; one more is refused with "
    "`too_many_tokens` (409) until one is revoked."
)
"""OpenAPI description of ``POST /tokens/login``, built from the token cap so it cannot drift."""
_THROTTLED: Final[dict[int | str, dict[str, object]]] = {
    429: {
        "description": (
            "Too many failed sign-ins (`rate_limited`); try again after `Retry-After` seconds."
        ),
        "content": {"application/json": {"schema": {"$ref": "#/components/schemas/ErrorResponse"}}},
        "headers": {
            "Retry-After": {
                "description": "Seconds to wait before the next attempt.",
                "schema": {"type": "integer"},
            }
        },
    }
}
"""The sign-in throttle's answer, on the two routes that check a password. The body is the API's
shared error shape, referenced by name (it is defined by the app, not by this domain).
"""


class CookieAttributes(TypedDict):
    """The attributes of the session cookie, as ``set_cookie`` and ``delete_cookie`` take them."""

    path: str
    """Path the cookie is sent for."""
    httponly: bool
    """Whether scripts are kept from reading it."""
    samesite: Literal["lax"]
    """When a cross-site request carries it."""


COOKIE_ATTRS: Final[CookieAttributes] = {"path": COOKIE_PATH, "httponly": True, "samesite": "lax"}
"""Shared by ``set_cookie`` and ``delete_cookie``: a deletion only works if the attributes match."""

GITHUB_MAX_TEAM_PAGES: Final[int] = 100
"""Maximum GitHub team pages per check; reaching an unfinished bound fails closed."""

OAUTH_CLIENT_BASIC: Final[str] = "client_secret_basic"
"""OAuth client authentication using the HTTP Basic header."""

OAUTH_CLIENT_POST: Final[str] = "client_secret_post"
"""OAuth client authentication using token form fields (GitHub OAuth Apps)."""

TEXT_SCALES: Final[tuple[int, ...]] = (90, 100, 110, 125, 150)
"""The text sizes the interface offers, in percent of its default size (#487); the same as
``models.TextScale``, which types them."""

ACCOUNTS_PER_QUERY: Final[int] = 500
"""How many account IDs one ``IN (...)`` list holds when the leaderboard asks who opted in
(#510); longer lists are asked in turns, within every database's limit on bound parameters."""

GITHUB_ORG_PATTERN: Final[str] = r"[A-Za-z0-9][A-Za-z0-9-]*"
"""A GitHub organization's login, as a role rule names it."""
GITHUB_TEAM_PATTERN: Final[str] = r"[A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9][A-Za-z0-9_-]*"
"""A GitHub team as ``org/team-slug``, as a role rule names it."""
ROLE_RULES_ACTION: Final[str] = "manages role rules"
"""What only an operator does with role rules (#577), for the refusal."""

DEFAULT_LIBRARY_ROLE_RULE: Final[str] = "config:default_library_role"
"""The ID of the read-only rule ``[auth].default_library_role`` shows as."""
