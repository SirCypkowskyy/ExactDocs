"""The ``[auth]`` section: sign-in providers, Cloudflare Access and who may create libraries."""

import re

from pydantic import BaseModel, ConfigDict, Field, field_validator

from exactdocs.bootstrap.settings._auth._cloudflare import CloudflareAccessSettings
from exactdocs.bootstrap.settings._auth._sign_in import SignInProviderSettings
from exactdocs.identity.constants import LOCAL_SIGN_IN, PROVIDER_NAME_PATTERN
from exactdocs.identity.models import LibraryRole


class LibraryCreationSettings(BaseModel):
    """Operator-managed library creation permission; supplying an empty table restricts users."""

    model_config = ConfigDict(use_attribute_docstrings=True, frozen=True, extra="forbid")

    users: frozenset[str] = frozenset()
    """Exact stable account IDs, never usernames."""
    groups: frozenset[str] = frozenset()
    """Exact mapped provider groups, including their configured prefixes."""


class AuthSettings(BaseModel):
    """The ``auth`` section: sign-in through identity providers (``EXACTDOCS_AUTH__...``)."""

    model_config = ConfigDict(use_attribute_docstrings=True, frozen=True)

    library_creation: LibraryCreationSettings | None = None
    """None preserves existing creation access; an empty section permits operators only."""
    providers: dict[str, SignInProviderSettings] = Field(default_factory=dict)
    """Named identity providers (`[auth.providers.<name>]`); names are lower-case `[a-z0-9-]`.
    Configured or not decides whether external sign-in is offered; password sign-in stays."""
    revalidate_poll_seconds: float = Field(default=300, gt=0)
    """How often the server looks for external identities whose memberships are due a check."""
    cloudflare_access: CloudflareAccessSettings | None = None
    """Sign in by the Cloudflare Access identity of each request (`[auth.cloudflare_access]`);
    off when unset."""
    default_library_role: str | None = None
    """The library role every enabled account holds on every library that is not private (local
    accounts and those of any provider, Cloudflare Access included); only `viewer`. Unset, an
    account holds only the roles it was given and its rules give."""

    @field_validator("default_library_role")
    @classmethod
    def _read_only_default(cls, value: str | None) -> str | None:
        """Refuse a default library role other than ``viewer``.

        Args:
            value: The configured role, if any.

        Returns:
            The role, unchanged.

        Raises:
            ValueError: It is anything but ``viewer``.
        """
        if value is not None and value != LibraryRole.VIEWER.value:
            message = (
                f"default_library_role {value!r} is not allowed: only 'viewer' can be given to"
                " every account, so a default role never lets anyone change a library"
            )
            raise ValueError(message)
        return value

    @field_validator("providers")
    @classmethod
    def _names(cls, value: dict[str, SignInProviderSettings]) -> dict[str, SignInProviderSettings]:
        """Refuse provider names that cannot go in a URL or a username, or that name local accounts.

        Args:
            value: The providers, by name.

        Returns:
            The providers, unchanged.

        Raises:
            ValueError: A name is not lower-case ``[a-z0-9-]``, or is ``LOCAL_SIGN_IN`` (the users
                list's filter value for local accounts).
        """
        for name in value:
            if not re.fullmatch(PROVIDER_NAME_PATTERN, name):
                message = f"provider name {name!r} must be lower-case letters, digits and hyphens"
                raise ValueError(message)
            if name == LOCAL_SIGN_IN:
                message = f"provider name {name!r} is taken: it names local (password) accounts"
                raise ValueError(message)
        return value
