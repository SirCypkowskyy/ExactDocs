"""Sign-in providers, account links and external sign-in."""

from datetime import datetime
from typing import Literal, Self

from pydantic import (
    Field,
    SecretStr,
)

from exactdocs.identity.constants import (
    ICON_PATH,
    MAX_RETURN_TO_LENGTH,
)
from exactdocs.identity.dtos._accounts import AccountSummary
from exactdocs.identity.dtos._base import Dto
from exactdocs.identity.dtos._users import SessionGrant
from exactdocs.identity.models import (
    SignInPolicy,
)


class SignInProviderSummary(Dto):
    """A configured identity provider, as the sign-in page offers it."""

    name: str
    """The provider's name: sign in at `GET /api/v1/auth/{name}/start`."""
    display_name: str
    """What its sign-in button says."""
    icon: Literal["discord", "github", "google", "microsoft"] | None = None
    """The built-in icon its button shows (the web UI ships these); `null` when it has none, or
    an icon of its own (`icon_url`)."""
    icon_url: str | None = None
    """Where ExactDocs serves the provider's own icon, an operator's file (a same-origin path,
    `/api/v1/auth/{name}/icon?v=<version>`, which changes with the icon); `null` when it has
    none."""

    @classmethod
    def from_model(cls, policy: SignInPolicy) -> Self:
        """Map a provider's policy to what the sign-in page shows.

        Args:
            policy: The provider's policy.

        Returns:
            Its name, display name and icon.
        """
        icon_url = None
        if policy.icon_file is not None:
            icon_url = f"{ICON_PATH.format(name=policy.name)}?v={policy.icon_file.version}"
        return cls(
            name=policy.name,
            display_name=policy.display_name,
            icon=None if policy.icon is None else policy.icon.value,
            icon_url=icon_url,
        )


class AccountProvider(SignInProviderSummary):
    """A provider as the signed-in person's Account settings show it: linked or not."""

    configured: bool
    """`false` for an identity linked through a provider that is no longer configured (or
    through Cloudflare Access): it signs nobody in, and only unlinking it is offered."""
    linked: bool
    """Whether an identity of this provider is linked to the account."""
    origin: bool
    """Whether the account was created through this provider. An account without a password
    follows it (its role, groups and access) and always keeps it."""
    linked_at: datetime | None
    """When the person linked it here; `null` for the origin, and when it is not linked."""
    last_signed_in_at: datetime | None
    """The latest sign-in through it (or when it was linked); `null` when it is not linked."""
    can_link: bool
    """Whether `POST /api/v1/account/providers/{name}/link` may start: configured, not linked."""
    can_unlink: bool
    """Whether `DELETE /api/v1/account/providers/{name}` may unlink it: linked, and not the
    account's only way to sign in."""


class AccountProviders(Dto):
    """The signed-in account's ways to sign in: its password and its providers."""

    has_password: bool
    """Whether the account has a password (it always keeps that way in)."""
    providers: list[AccountProvider]
    """Every configured provider, in configuration order, then every identity linked through a
    provider no longer configured."""


class StartAccountLinkRequest(Dto):
    """Where to come back to once the provider linked the identity (or refused it)."""

    return_to: str | None = Field(default=None, max_length=4 * MAX_RETURN_TO_LENGTH)
    """A path on this server; default `/account`. `?linked=<provider>` or
    `?link_error=<code>` is added to it."""


class StartAccountLinkCommand(StartAccountLinkRequest):
    """Start linking an identity of a provider to the signed-in account."""

    provider: str
    """The provider's name."""


class AccountLinkStart(Dto):
    """A started link: send the browser to ``redirect_url`` (the binding cookie is set)."""

    redirect_url: str
    """The identity provider's authorization URL: the browser goes there next."""


class ProviderIconFile(Dto):
    """A provider's own icon, as ExactDocs serves it."""

    media_type: Literal["image/png", "image/webp", "image/svg+xml"]
    """Its type, checked from its content."""
    content: bytes = Field(repr=False)
    """The file's bytes (an SVG's sanitised)."""
    version: str
    """A short digest of the content, its ETag."""


class SessionState(Dto):
    """What the UI needs to know first: is setup due, is anyone signed in, and who."""

    state: Literal["setup_required", "signed_out", "signed_in"]
    """`setup_required` while no account exists, else whether the caller is signed in."""
    account: AccountSummary | None = None
    """The signed-in account; `null` unless `state` is `signed_in`."""
    providers: list[SignInProviderSummary] = Field(default_factory=list)
    """The identity providers one may sign in with besides a password; empty when none is
    configured (and while setup is due: the first admin is always local)."""
    source: Literal["session", "cloudflare_access"] | None = None
    """How the caller is signed in: an ExactDocs session cookie, or the Cloudflare Access token
    of the request; `null` unless `state` is `signed_in`."""
    sign_out_url: str | None = None
    """Where to send the browser to sign out when `source` is `cloudflare_access` (Access's own
    logout: ending the ExactDocs session alone would sign it in again); `null` otherwise."""


class StartExternalSignInCommand(Dto):
    """Start signing in through an identity provider."""

    provider: str
    """The provider's name."""
    return_to: str | None = Field(default=None, max_length=4 * MAX_RETURN_TO_LENGTH)
    """Where to go once signed in: a path on this server; anything else means `/`."""


class ExternalSignInStart(Dto):
    """A started external sign-in: send the browser to ``redirect_url`` with the binding cookie."""

    redirect_url: str
    """The identity provider's authorization URL."""
    binding: SecretStr
    """The secret that binds the attempt to this browser, handed to it as a cookie."""
    max_age: int
    """Seconds the attempt may take."""


class FinishExternalSignInCommand(Dto):
    """The identity provider's callback, with the browser's binding cookie."""

    provider: str
    """The provider's name, from the callback's path."""
    binding: SecretStr | None = None
    """The browser's binding cookie, if it sent one."""
    state: str | None = Field(default=None, max_length=512)
    """`state`, as the provider sent it back."""
    code: str | None = Field(default=None, max_length=4096)
    """The authorization code."""
    error: str | None = Field(default=None, max_length=256)
    """The provider's error, when it did not sign the person in."""


class ExternalSignInResult(Dto):
    """A finished external sign-in or link: the new session, and where the browser goes now."""

    session: SessionGrant | None
    """The new session; ``None`` after a link (the person stays signed in as they were)."""
    return_to: str
    """The same-origin path the sign-in or link was started for."""
    linked: str | None = None
    """After a link, the provider the identity was linked through; ``None`` after a sign-in."""


class RevalidationReport(Dto):
    """What one revalidation pass did with the external identities that were due."""

    extended: int = 0
    """Still allowed: access moved forward, groups and role refreshed."""
    revoked: int = 0
    """Membership lost or token refused: access ended, sessions deleted."""
    unreachable: int = 0
    """The provider could not be reached: access left as it was (it ends after the grace)."""
    superseded: int = 0
    """The link changed while the provider answered (a disable, a revocation or a sign-in):
    the answer was dropped and the newer state kept."""
