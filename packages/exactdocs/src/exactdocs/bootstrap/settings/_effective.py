"""Load and validate ExactDocs configuration from the environment and files.

Settings is the last part: the checks across fields and the values derived from them.
"""

import os
from collections.abc import Mapping
from pathlib import Path
from typing import Self
from urllib.parse import urlsplit

from pydantic import field_validator, model_validator
from sqlalchemy.engine import URL, make_url
from sqlalchemy.exc import ArgumentError

from exactdocs.bootstrap.constants import LOCAL_HOSTS, MODELS_SUBDIR
from exactdocs.bootstrap.network.outbound import resolve as resolve_outbound_settings
from exactdocs.bootstrap.settings._validation import CheckedSettings
from exactdocs.bootstrap.storage import constants as storage_constants
from exactdocs_kernel import OutboundNetwork


class Settings(CheckedSettings):
    """Runtime configuration, read from ``EXACTDOCS_*`` environment variables (and a ``.env``)."""

    @property
    def cookies_always_secure(self) -> bool:
        """Whether every cookie ExactDocs sets is ``Secure``, whatever the request's scheme.

        Forced by ``secure_cookies``, or implied by an ``https://`` ``public_url``: browsers
        reach the server over HTTPS then, even when the proxy in front does not say so.

        Returns:
            ``True`` when the cookies are always ``Secure``.
        """
        return self.secure_cookies or (self.public_url or "").startswith("https://")

    @field_validator("public_url", mode="before")
    @classmethod
    def _public_url(cls, value: object) -> object:
        """Read the public URL without its trailing slash; blank is unset.

        Args:
            value: The raw setting.

        Returns:
            The URL, or ``None``.

        Raises:
            ValueError: It is not an absolute http(s) URL without a path, query or fragment.
        """
        if not isinstance(value, str):
            return value
        url = value.strip().rstrip("/")
        if not url:
            return None
        parts = urlsplit(url)
        if parts.scheme not in {"http", "https"} or not parts.netloc or parts.path:
            message = "EXACTDOCS_PUBLIC_URL must be like https://docs.example.com (no path)"
            raise ValueError(message)
        if parts.query or parts.fragment:
            message = "EXACTDOCS_PUBLIC_URL may not hold a query or a fragment"
            raise ValueError(message)
        return url

    @model_validator(mode="after")
    def _public_url_for_providers(self) -> Self:
        """Require ``public_url`` once a sign-in provider is configured.

        Returns:
            The settings, unchanged.

        Raises:
            ValueError: A provider is configured without ``EXACTDOCS_PUBLIC_URL``.
        """
        if self.auth.providers and self.public_url is None:
            message = (
                "EXACTDOCS_PUBLIC_URL is required once a sign-in provider is configured: it "
                "gives the redirect URI <public_url>/api/v1/auth/<name>/callback"
            )
            raise ValueError(message)
        return self

    @field_validator("mcp_oauth_provider", mode="before")
    @classmethod
    def _blank_mcp_oauth_provider_is_unset(cls, value: object) -> object:
        """Treat a blank value as unset.

        Args:
            value: The raw setting.

        Returns:
            ``None`` for blank text, otherwise the value unchanged.
        """
        return None if isinstance(value, str) and not value.strip() else value

    @model_validator(mode="after")
    def _mcp_oauth_provider_is_configured(self) -> Self:
        """Require the MCP OAuth provider to be a configured sign-in provider with a secret.

        Returns:
            The settings, unchanged.

        Raises:
            ValueError: The name is not under ``auth.providers``, or that provider has no
                client secret (the proxy derives its token signing key from it).
        """
        name = self.mcp_oauth_provider
        if name is None:
            return self
        provider = self.auth.providers.get(name)
        if provider is None:
            message = (
                f"EXACTDOCS_MCP_OAUTH_PROVIDER={name!r} is not a configured sign-in provider "
                f"(configured: {', '.join(sorted(self.auth.providers)) or 'none'})"
            )
            raise ValueError(message)
        if provider.client_secret is None and provider.client_secret_file is None:
            message = f"sign-in provider {name!r} needs a client secret to serve MCP OAuth"
            raise ValueError(message)
        return self

    @field_validator("allowed_hosts", "allowed_origins", "mcp_import_hosts", mode="before")
    @classmethod
    def _split_csv(cls, value: object) -> object:
        """Split a comma-separated environment value into its non-blank items.

        Args:
            value: The raw setting.

        Returns:
            The trimmed items for text, the value otherwise.
        """
        if isinstance(value, str):
            return [item.strip() for item in value.split(",") if item.strip()]
        return value

    @property
    def effective_database_url(self) -> str:
        """``EXACTDOCS_DATABASE_URL``, or a SQLite file in the data directory.

        SQLite runs on aiosqlite, PostgreSQL on psycopg 3: ``postgresql://`` and
        ``postgresql+psycopg://`` both name it. A libSQL server (``libsql://host``, #474) runs
        on SQLite's dialect over Turso's driver (``sqlite+libsql``). Any other driver is left as
        written, and ``open_database`` refuses it.
        """
        if self.database_url:
            url = make_url(self.database_url)
        else:
            url = URL.create("sqlite", database=(self.data_dir / "exactdocs.db").as_posix())
        if url.drivername in {storage_constants.LIBSQL_SCHEME, storage_constants.LIBSQL_DRIVER}:
            url = url.set(drivername=storage_constants.LIBSQL_DRIVER)
        elif url.get_backend_name() == "sqlite":
            url = url.set(drivername="sqlite+aiosqlite")
        elif url.drivername in storage_constants.POSTGRES_DRIVERS:
            url = url.set(drivername=storage_constants.POSTGRES_DRIVER)
        return url.render_as_string(hide_password=False)

    @property
    def effective_models_dir(self) -> Path:
        """``EXACTDOCS_MODELS_DIR``, or ``models`` in the data directory."""
        return self.models_dir or self.data_dir / MODELS_SUBDIR

    @property
    def uses_postgres(self) -> bool:
        """Whether the database is PostgreSQL (``False`` for SQLite and for an invalid URL)."""
        try:
            return make_url(self.effective_database_url).get_backend_name() == "postgresql"
        except ArgumentError:
            return False

    @property
    def trusted_hosts(self) -> list[str]:
        """Host names the app answers to: localhost plus the configured ones."""
        return [*LOCAL_HOSTS, *self.allowed_hosts]

    def outbound(self, environ: Mapping[str, str] = os.environ) -> OutboundNetwork:
        """Resolve the outbound proxy, ``NO_PROXY`` and CA bundle every client uses (#538).

        Args:
            environ: The process environment: the standard variables these settings replace.

        Returns:
            The settings (``outbound.resolve`` raises ``ValueError`` for an unusable proxy or CA
            bundle; the container turns it into a ``StartupError``).
        """
        return resolve_outbound_settings(
            environ,
            http_proxy=None if self.http_proxy is None else self.http_proxy.get_secret_value(),
            https_proxy=None if self.https_proxy is None else self.https_proxy.get_secret_value(),
            no_proxy=self.no_proxy,
            ca_bundle=None if self.ca_bundle is None else str(self.ca_bundle),
        )
