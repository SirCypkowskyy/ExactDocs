"""A sign-in provider: its defaults, what it derives from its fields, and their checks."""

import re
from typing import Literal, Self
from urllib.parse import urlsplit

from pydantic import field_validator, model_validator

from exactdocs.bootstrap.constants import MICROSOFT_LOGIN, SIGN_IN_PRESETS
from exactdocs.bootstrap.settings._auth._sign_in_fields import SignInProviderFields
from exactdocs.bootstrap.settings._presets import is_preset, preset
from exactdocs.identity.adapters.driven.oidc import secure_url
from exactdocs.identity.constants import TENANT_PLACEHOLDER


class SignInProviderSettings(SignInProviderFields):
    """An identity provider to sign in with (``[auth.providers.<name>]`` in the TOML file).

    Or ``EXACTDOCS_AUTH__PROVIDERS__<NAME>__<FIELD>`` in the environment, where lists are JSON
    (``EXACTDOCS_AUTH__PROVIDERS__CORP__ALLOWED_GROUPS='["payments"]'``). The TOML file may
    not hold ``client_secret``: use ``client_secret_file`` or the environment. ADFS 2016+ is
    an ``oidc`` provider (issuer ``https://<host>/adfs``).
    """

    @property
    def protocol(self) -> Literal["oidc", "oauth2", "github"]:
        """The protocol the provider speaks: a preset's, or its kind.

        Returns:
            `oauth2` for Discord, `oidc` for Google and Microsoft, else the kind.
        """
        match self.kind:
            case "discord":
                return "oauth2"
            case "google" | "microsoft":
                return "oidc"
            case kind:
                return kind

    @property
    def creates_accounts(self) -> bool:
        """Whether an identity's first sign-in creates its account.

        Returns:
            `auto_create_users`, by default true except for the presets.
        """
        if self.auto_create_users is not None:
            return self.auto_create_users
        return self.kind not in SIGN_IN_PRESETS

    @property
    def admits_anyone(self) -> bool:
        """Whether everyone the provider vouches for is admitted (no group decides).

        True with `allow_any_user`; for GitHub with membership filters and no `allowed_groups`
        (the filters decide); and for a provider that creates no accounts and names no
        `allowed_groups`: only identities people linked themselves sign in there.

        Returns:
            Whether the policy admits anyone.
        """
        if self.allow_any_user or self.allowed_groups:
            return self.allow_any_user
        return (self.kind == "github" and bool(self.allowed_orgs or self.allowed_teams)) or (
            not self.creates_accounts
        )

    @property
    def built_in_icon(self) -> Literal["discord", "github", "google", "microsoft"] | None:
        """The built-in icon of the provider's buttons.

        Returns:
            `icon`; else the preset's (GitHub's for `github`) unless `icon_file` is set.
        """
        if self.icon is not None or self.icon_file is not None:
            return self.icon
        match self.kind:
            case "discord" | "github" | "google" | "microsoft":
                return self.kind
            case _:
                return None

    @property
    def discovery_url(self) -> str:
        """Where the OpenID Connect discovery document is.

        Returns:
            The tenant's for a Microsoft multi-tenant or personal-accounts provider, else
            `<issuer>/.well-known/openid-configuration`.
        """
        if self.kind == "microsoft" and self.tenant is not None:
            return f"{MICROSOFT_LOGIN}/{self.tenant}/v2.0/.well-known/openid-configuration"
        return f"{self.issuer.rstrip('/')}/.well-known/openid-configuration"

    @field_validator("client_secret", "client_secret_file", "display_name", mode="before")
    @classmethod
    def _blank_is_unset(cls, value: object) -> object:
        """Treat a blank value as unset.

        Args:
            value: The raw value.

        Returns:
            ``None`` for blank text, otherwise the value unchanged.
        """
        return None if isinstance(value, str) and not value.strip() else value

    @model_validator(mode="before")
    @classmethod
    def _provider_defaults(cls, value: object) -> object:
        """Supply protocol-specific scopes and the OAuth2 default linking issuer.

        Args:
            value: Raw provider settings.

        Returns:
            Settings with protocol defaults, leaving explicit values intact.
        """
        if not isinstance(value, dict):
            return value
        data = dict(value)
        kind = data.get("kind")
        if is_preset(kind):
            return preset(kind, data)
        if kind == "github":
            data["scopes"] = ["read:user", "read:org"]
        elif kind == "oauth2":
            scopes = data.get("scopes", [])
            if isinstance(scopes, list) and "offline_access" not in scopes:
                data["scopes"] = [*scopes, "offline_access"]
            if not data.get("issuer") and isinstance(data.get("token_url"), str):
                parts = urlsplit(data["token_url"])
                data["issuer"] = f"{parts.scheme}://{parts.netloc}"
        return data

    def _github_consistent(self) -> None:
        """Validate GitHub endpoints and configured organization/team path components.

        Raises:
            ValueError: An endpoint is insecure or a membership filter is malformed.
        """
        if not secure_url(self.base_url) or (
            self.api_url is not None and not secure_url(self.api_url)
        ):
            message = "GitHub base_url and api_url must be secure URLs"
            raise ValueError(message)
        for org in self.allowed_orgs:
            if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]*", org):
                message = "allowed_orgs must contain organization names"
                raise ValueError(message)
        for team in self.allowed_teams:
            if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9][A-Za-z0-9_-]*", team):
                message = "allowed_teams must contain org/team-slug names"
                raise ValueError(message)

    def _preset_consistent(self) -> None:
        """Refuse a tenant outside Microsoft, a Microsoft provider without one, and two icons.

        Raises:
            ValueError: One of those.
        """
        if (self.kind == "microsoft") != (self.tenant is not None):
            message = "tenant is required for kind = microsoft, and only there"
            raise ValueError(message)
        if TENANT_PLACEHOLDER in self.issuer and self.kind != "microsoft":
            message = f"only kind = microsoft has a multi-tenant issuer ({TENANT_PLACEHOLDER})"
            raise ValueError(message)
        if self.icon is not None and self.icon_file is not None:
            message = "set icon or icon_file, not both"
            raise ValueError(message)

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        """Refuse a provider that would sign in nobody on purpose, or insecurely.

        Returns:
            The settings, unchanged.

        Raises:
            ValueError: The issuer is not HTTPS (nor loopback HTTP), `openid` is not asked for,
                both secret settings are given, nobody is admitted without `allow_any_user`, or
                a preset's own settings are not consistent.
        """
        if self.kind == "github":
            self._github_consistent()
        self._preset_consistent()
        if self.protocol == "oauth2":
            endpoints = (self.authorization_url, self.token_url, self.userinfo_url)
            if not all(isinstance(url, str) and secure_url(url) for url in endpoints):
                message = "oauth2 requires secure authorization_url, token_url and userinfo_url"
                raise ValueError(message)
        if self.kind != "github" and not secure_url(self.issuer):
            message = "issuer must be an https:// URL (http:// only to a loopback host)"
            raise ValueError(message)
        if self.protocol == "oidc" and "openid" not in self.scopes:
            message = "scopes must include openid"
            raise ValueError(message)
        if self.client_secret is not None and self.client_secret_file is not None:
            message = "set client_secret or client_secret_file, not both"
            raise ValueError(message)
        if not self.allowed_groups and not self.admits_anyone:
            message = "set allowed_groups, or allow_any_user = true to admit everyone"
            raise ValueError(message)
        self._rules_consistent()
        return self

    def _rules_consistent(self) -> None:
        """Refuse rules this provider's accounts could never match.

        Raises:
            ValueError: A GitHub source outside GitHub, a role claim on GitHub, or a role rule
                without `role_claim`.
        """
        if self.kind == "github" and self.role_claim is not None:
            message = "role_claim is for OIDC and OAuth2 providers, not github"
            raise ValueError(message)
        for rule in self.rules:
            kind, _ = rule.source
            if kind.startswith("github_") and self.kind != "github":
                message = f"a {kind} rule needs kind = github"
                raise ValueError(message)
            if kind == "role" and self.role_claim is None:
                message = "a role rule needs role_claim"
                raise ValueError(message)
