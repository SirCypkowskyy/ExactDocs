"""Sign-in through an identity provider (OAuth 2, OIDC, GitHub) or Cloudflare Access."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime
from urllib.parse import urlsplit

from exactdocs.identity.constants import (
    ACCESS_LOGOUT_PATH,
    ACCESS_PROVIDER,
    RESERVED_IN_USERNAME,
    SIGN_IN_ATTEMPT_LIFETIME,
)
from exactdocs.identity.errors import InvalidUsernameError
from exactdocs.identity.models._accounts import AccountId, Role, Username


@dataclass(frozen=True, slots=True, kw_only=True)
class ExternalClaims:
    """Who an identity provider says signed in, already validated by the provider's adapter."""

    issuer: str
    """The issuer (an OIDC provider's ``iss``): with ``subject``, the person's stable identity."""
    subject: str
    """The person's identifier at the issuer (``sub``), never reassigned."""
    username: str | None = None
    """The preferred login name, if the provider sends one (only used to name a new account)."""
    email: str | None = None
    """The email address, if the provider sends one (only its local part names an account)."""
    groups: frozenset[str] = frozenset()
    """The person's groups, as the provider names them."""
    roles: frozenset[str] = frozenset()
    """The values of the provider's role claim (Entra ID app roles, Keycloak client roles)."""


@dataclass(frozen=True, slots=True, kw_only=True)
class ExternalGrant:
    """What a successful code exchange or refresh gives: the claims and a refresh token."""

    claims: ExternalClaims
    """Who signed in, and their groups."""
    refresh_token: str | None = field(default=None, repr=False)
    """Lets the memberships be checked again later; ``None`` when the provider issued none."""


@dataclass(frozen=True, slots=True, kw_only=True)
class ExternalIdentity:
    """An identity at a provider, linked to one account by (issuer, subject) and nothing else.

    An account has at most one identity per provider. The one it was created through is its
    *origin* (``linked_at`` is ``None``): an account without a password follows it, its role, its
    groups and its access (``access_until``). The others were linked by the account's owner from
    Account settings: they only sign the account in, and their times of access mean nothing.
    """

    issuer: str
    """The provider's issuer."""
    subject: str
    """The person's identifier at the issuer."""
    account_id: AccountId
    """The linked account."""
    provider: str
    """The configured provider it signed in through (its name)."""
    sealed_tokens: str | None = field(default=None, repr=False)
    """The refresh token, sealed by the secret box; ``None`` when there is none (or it was
    revoked)."""
    signed_in_at: datetime
    """The latest sign-in through the provider."""
    checked_at: datetime
    """The latest successful check of the memberships (a sign-in or a revalidation)."""
    next_check_at: datetime
    """When the memberships are due to be checked again."""
    access_until: datetime
    """Sessions and API tokens of the account are refused from then on, until a sign-in or a
    revalidation moves it forward."""
    linked_at: datetime | None = None
    """When the account's owner linked it from Account settings; ``None`` for the account's
    origin (the identity it was created through)."""

    @property
    def is_origin(self) -> bool:
        """Whether the account was created through this identity (and follows it).

        Returns:
            ``True`` unless it was linked from Account settings.
        """
        return self.linked_at is None

    def has_access(self, now: datetime) -> bool:
        """Whether the account may be used at ``now``.

        Args:
            now: The current time.

        Returns:
            ``True`` before ``access_until``.
        """
        return now < self.access_until


@dataclass(frozen=True, slots=True, kw_only=True)
class SignInAttempt:
    """An external sign-in that was started and has not come back yet. Usable once.

    Kept in the database, so the callback may reach another process than the start did.
    """

    binding_hash: str = field(repr=False)
    """SHA-256 of the random value in the browser's binding cookie (see ``hash_token``)."""
    provider: str
    """The provider the sign-in was started with."""
    state: str = field(repr=False)
    """Must come back unchanged from the provider."""
    nonce: str = field(repr=False)
    """Must be in the ID token."""
    code_verifier: str = field(repr=False)
    """The PKCE verifier; the provider saw only its S256 challenge."""
    return_to: str
    """Where the browser goes once signed in (a same-origin path)."""
    created_at: datetime
    """When the sign-in was started."""
    link_session_hash: str | None = field(default=None, repr=False)
    """For a link from Account settings: the hash of the session that started it, which the
    callback must come back with (the identity is linked to its account, nobody is signed in);
    ``None`` for a sign-in."""

    def is_expired(self, now: datetime) -> bool:
        """Whether the attempt came back too late.

        Args:
            now: The current time.

        Returns:
            ``True`` once ``SIGN_IN_ATTEMPT_LIFETIME`` has passed since it started.
        """
        return now >= self.created_at + SIGN_IN_ATTEMPT_LIFETIME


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


@dataclass(frozen=True, slots=True, kw_only=True)
class AccessClaims:
    """Who Cloudflare Access says is calling, already checked by the verifier.

    A person has ``email`` and ``subject`` (Access's ``sub``, stable for the person within the
    team); a service token has ``common_name`` (its client ID) and an empty ``subject``.
    """

    issuer: str
    """The team domain that signed the token (its ``iss``)."""
    subject: str
    """The person's identifier at the team (``sub``); empty for a service token."""
    email: str | None = None
    """The person's email address; ``None`` for a service token."""
    common_name: str | None = None
    """The service token's client ID; ``None`` for a person."""


@dataclass(frozen=True, slots=True, kw_only=True)
class AccessPolicy:
    """Who Cloudflare Access may sign in, and as which account.

    People are linked to an account by (team domain, Access ``sub``); a first visit creates the
    account only with ``auto_create_users``. ``admin_emails`` decides their role at every visit.
    A service token acts as the existing account its client ID is mapped to, and nothing else.
    """

    team_domain: str
    """``https://<team>.cloudflareaccess.com``: the tokens' issuer, without a trailing slash."""
    admin_emails: frozenset[str] = frozenset()
    """Emails (case-folded) whose accounts are ``admin``; everyone else Access creates is
    ``user``."""
    auto_create_users: bool = True
    """Create the account of a person's first visit; when off, only people linked already get in.
    """
    service_tokens: Mapping[str, Username] = field(default_factory=dict)
    """Service token client ID (``common_name``) to the username of the account it acts as."""

    def __post_init__(self) -> None:
        """Normalize the team domain and the admin emails.

        Raises:
            ValueError: The team domain is not an ``https://`` origin.
        """
        domain = self.team_domain.rstrip("/")
        parts = urlsplit(domain)
        if parts.scheme != "https" or not parts.hostname or parts.path:
            message = (
                "the Cloudflare Access team domain must be like https://<team>.cloudflareaccess.com"
            )
            raise ValueError(message)
        object.__setattr__(self, "team_domain", domain)
        object.__setattr__(
            self, "admin_emails", frozenset(email.strip().casefold() for email in self.admin_emails)
        )

    @property
    def provider(self) -> str:
        """The provider name Access accounts are linked under.

        Returns:
            ``cloudflare-access``.
        """
        return ACCESS_PROVIDER

    @property
    def sign_out_url(self) -> str:
        """Where the browser goes to sign out of Access (and so of ExactDocs).

        Returns:
            The team's logout URL.
        """
        return f"{self.team_domain}{ACCESS_LOGOUT_PATH}"

    def role_for(self, email: str) -> Role:
        """Return the role of the person with this email.

        Args:
            email: The person's email.

        Returns:
            ``admin`` when listed in ``admin_emails``, else ``user``.
        """
        return Role.ADMIN if email.strip().casefold() in self.admin_emails else Role.USER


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
