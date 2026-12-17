"""Usernames a first sign-in may take: through a provider, or a first Cloudflare Access visit."""

from exactdocs.identity.constants import ACCESS_PROVIDER, RESERVED_IN_USERNAME
from exactdocs.identity.errors import InvalidUsernameError
from exactdocs.identity.models import ExternalClaims, Username


def access_username_candidates(email: str) -> list[Username]:
    """Return the usernames a person's first Cloudflare Access visit may take, in order.

    The whole email, then its local part, then ``<local part>@cloudflare-access``; a name that is
    not a valid username or holds ``RESERVED_IN_USERNAME`` is skipped.

    Args:
        email: The person's email.

    Returns:
        The candidates, best first.
    """
    local = email.partition("@")[0]
    candidates: list[Username] = []
    for name in (email, local, f"{local}@{ACCESS_PROVIDER}"):
        try:
            username = Username(name)
        except InvalidUsernameError:
            continue
        if RESERVED_IN_USERNAME not in username.value and username not in candidates:
            candidates.append(username)
    return candidates


def username_candidates(claims: ExternalClaims, provider: str) -> list[Username]:
    """Return the usernames a first external sign-in may take, in order.

    The provider's username, else the local part of the email; then the same with ``@<provider>``
    after it. A name holding ``RESERVED_IN_USERNAME``, or not a valid username, is skipped.

    Args:
        claims: Who signed in.
        provider: The provider's name.

    Returns:
        The candidates, best first; empty when the provider sent nothing usable.
    """
    base = claims.username or (claims.email.partition("@")[0] if claims.email else None)
    if not base:
        return []
    candidates: list[Username] = []
    for name in (base, f"{base}@{provider}"):
        try:
            username = Username(name)
        except InvalidUsernameError:
            continue
        if RESERVED_IN_USERNAME not in username.value and username not in candidates:
            candidates.append(username)
    return candidates
