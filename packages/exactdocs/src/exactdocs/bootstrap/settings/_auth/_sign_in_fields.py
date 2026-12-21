"""The fields of a sign-in provider, as the configuration gives them."""

from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, SecretStr

from exactdocs.bootstrap.settings._auth._role_rules import RoleRuleSettings


class SignInProviderFields(BaseModel):
    """A sign-in provider's fields as configured, before its defaults and checks."""

    model_config = ConfigDict(use_attribute_docstrings=True, frozen=True, extra="forbid")

    kind: Literal["oidc", "oauth2", "github", "discord", "google", "microsoft"]
    """`oidc`: OpenID Connect with discovery, authorization code + PKCE S256 (Keycloak, Entra ID,
    Okta, Google, ADFS). `oauth2`: explicit endpoints/userinfo. `github`: OAuth App/membership.
    `discord`, `google`, `microsoft`: presets that need only the client ID and secret (and
    Microsoft's `tenant`)."""
    display_name: str | None = None
    """What the sign-in button says (`Sign in with <display_name>`); default: the preset's name
    (`Discord`, `Google`, `Microsoft`), else the provider's name."""
    tenant: str | None = None
    """Microsoft only (required): the directory (tenant) ID, a GUID, for one organization;
    `organizations` for any work or school account, `common` for those and personal accounts,
    `consumers` for personal accounts only."""
    auto_create_users: bool | None = None
    """Create an account at an identity's first sign-in. When false, only identities people
    linked to their account (Account settings) sign in. Default: true, except for the presets
    (`discord`, `google`, `microsoft`), where anyone could otherwise get an account."""
    icon: Literal["discord", "github", "google", "microsoft"] | None = None
    """A built-in icon for the buttons; default: the preset's (and GitHub's for `github`)."""
    icon_file: Path | None = None
    """An icon of the operator's own, served from ExactDocs: a PNG, WebP or SVG of at most
    64 KiB and 512x512 pixels (an SVG is sanitised). Read at start; not together with `icon`."""
    issuer: str = ""
    """The issuer URL, exactly as its discovery document's `issuer` says (HTTPS; plain HTTP only
    to a loopback host, for development)."""
    authorization_url: str | None = None
    """OAuth2 authorization endpoint (required for oauth2)."""
    token_url: str | None = None
    """OAuth2 token endpoint (required for oauth2)."""
    userinfo_url: str | None = None
    """OAuth2 authenticated userinfo endpoint (required for oauth2)."""
    subject_claim: str = "sub"
    """Stable OAuth2 subject claim, optionally a dotted path."""
    client_auth_method: Literal["client_secret_basic", "client_secret_post"] = "client_secret_basic"
    """OAuth2 token endpoint client authentication method."""
    base_url: str = "https://github.com"
    """GitHub web origin; GitHub Enterprise Server and *.ghe.com are supported."""
    api_url: str | None = None
    """Optional GitHub API URL override."""
    allowed_orgs: list[str] = Field(default_factory=list)
    """GitHub organizations; memberships must be active."""
    allowed_teams: list[str] = Field(default_factory=list)
    """GitHub teams in org/slug form; at least one is required when configured."""
    client_id: str = Field(min_length=1)
    """The client ID registered at the issuer."""
    client_secret: SecretStr | None = None
    """The client secret (environment only, never the TOML file); unset for a public client."""
    client_secret_file: Path | None = None
    """A file holding the client secret (Docker and Kubernetes secrets), read at every use."""
    scopes: list[str] = Field(
        default_factory=lambda: ["openid", "profile", "email", "offline_access"]
    )
    """Requested scopes: OIDC requires `openid`; OAuth2 adds `offline_access` for refresh tokens.
    GitHub always uses `read:user read:org`."""
    username_claim: str = "preferred_username"
    """The claim naming a new account (ADFS: `upn` or `unique_name`); when absent, the local part
    of the email. Only read when the account is created."""
    email_claim: str = "email"
    """The email claim."""
    groups_claim: str = "groups"
    """The groups claim, a dotted path (Keycloak: `realm_access.roles`; ADFS: `group`); read from
    userinfo when the ID token lacks it."""
    group_prefix: str = ""
    """Put before each group name ExactDocs stores for the account (e.g. `corp:`)."""
    allowed_groups: list[str] = Field(default_factory=list)
    """Groups (as the provider names them) whose members may sign in."""
    allow_any_user: bool = False
    """Admit everyone the provider vouches for; required when `allowed_groups` is empty."""
    admin_groups: list[str] = Field(default_factory=list)
    """Groups whose members are `admin` (else `user`), recomputed at every sign-in and
    revalidation."""
    role_claim: str | None = None
    """OIDC and OAuth2: a claim, a dotted path, whose values role rules can name (Entra ID app
    roles: `roles`; Keycloak client roles: `resource_access.<client>.roles`). Read beside the
    groups claim, from userinfo when the ID token lacks it."""
    rules: list[RoleRuleSettings] = Field(default_factory=list)
    """Role rules for this provider's accounts (`[[auth.providers.<name>.rules]]`); shown
    read-only beside the ones admins add in the UI."""
    configured_rules_only: bool = False
    """Only `admin_groups` and `rules` apply to this provider: rules added in the UI or over REST
    are refused for it, and any stored earlier are ignored."""
    revalidate_minutes: int = Field(default=60, ge=1)
    """How often memberships are checked again with the stored refresh token."""
    revalidate_grace_minutes: int = Field(default=1440, ge=1)
    """How long access lasts without a successful check (the provider unreachable, or no refresh
    token at all); then it fails closed until the next sign-in."""
