"""The ``[github_app]`` section: the GitHub App private repositories are read with."""

from pathlib import Path
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator, model_validator

from exactdocs.identity.adapters.driven.oidc import secure_url


class GitHubAppSettings(BaseModel):
    """The ``github_app`` section (``EXACTDOCS_GITHUB_APP__...``).

    The TOML file may not hold ``private_key``: use ``private_key_file`` or the environment.
    """

    model_config = ConfigDict(use_attribute_docstrings=True, frozen=True, extra="forbid")

    client_id: str = Field(min_length=1, pattern=r"^\S+$")
    """The app's client ID, from its settings page on GitHub."""
    private_key: SecretStr | None = None
    """The app's private key: the text of the `.pem` file GitHub generated. Line breaks may be
    written as `\\n`. Set this or `private_key_file`."""
    private_key_file: Path | None = None
    """The `.pem` file itself, read once at start: mount it from outside the data directory."""
    base_url: str = "https://github.com"
    """Where the repositories are: GitHub.com, an Enterprise Server or `https://<name>.ghe.com`."""
    api_url: str | None = None
    """The API's address. Unset, it follows from `base_url`: `https://api.github.com`,
    `https://api.<name>.ghe.com` or `<base_url>/api/v3`."""

    @field_validator("private_key", "private_key_file", "api_url", mode="before")
    @classmethod
    def _blank_is_unset(cls, value: object) -> object:
        """Treat a blank value as unset.

        Args:
            value: The raw value.

        Returns:
            ``None`` for blank text, otherwise the value unchanged.
        """
        return None if isinstance(value, str) and not value.strip() else value

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        """Refuse a missing or doubled key and an insecure address.

        Returns:
            The settings, unchanged.

        Raises:
            ValueError: Neither or both key settings are given, or an address is not HTTPS (nor
                loopback HTTP).
        """
        if (self.private_key is None) == (self.private_key_file is None):
            message = "set private_key or private_key_file (one of them)"
            raise ValueError(message)
        if not secure_url(self.base_url) or (
            self.api_url is not None and not secure_url(self.api_url)
        ):
            message = "base_url and api_url must be https:// URLs (http:// only to a loopback host)"
            raise ValueError(message)
        return self
