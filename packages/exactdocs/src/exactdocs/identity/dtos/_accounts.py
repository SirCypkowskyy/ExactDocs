"""The signed-in person: setup, sign-in, the session and token grants, their own password."""

from typing import Self

from pydantic import (
    AwareDatetime,
    Field,
    SecretStr,
)

from exactdocs.identity.constants import (
    MAX_PASSWORD_LENGTH,
    MAX_TOKEN_NAME_INPUT,
    MAX_USERNAME_LENGTH,
    MIN_PASSWORD_LENGTH,
    NEW_PASSWORD_DESCRIPTION,
    TOKEN_NAME_DESCRIPTION,
    USERNAME_DESCRIPTION,
)
from exactdocs.identity.dtos._base import Dto, LibrarySelection
from exactdocs.identity.models import (
    Account,
    Memberships,
)


class AccountSummary(Dto):
    """An account as the outside world sees it (never the password hash)."""

    id: str
    """Stable identifier of the account."""
    username: str
    """The login name, normalised (NFKC, trimmed, case-folded): `Admin` signs in as `admin`."""
    role: str
    """What the account may do: `admin` (an operator, who also manages accounts) or `user`."""
    has_password: bool = False
    """Whether the account has a local password: it signs in with it and may change it
    (`PUT /api/v1/account/password`). `false` for an account that only signs in through an
    identity provider (or Cloudflare Access), which has no password to change."""

    @classmethod
    def from_model(cls, account: Account) -> Self:
        """Map a domain entity to its boundary representation.

        Args:
            account: The account.

        Returns:
            Its summary.
        """
        return cls(
            id=account.id,
            username=account.username.value,
            role=account.role.value,
            has_password=not account.is_external,
        )


class ApiTokenIdentity(AccountSummary, LibrarySelection):
    """A verified API credential and the account it acts as; never parsed from token claims."""

    token_id: str
    """Stable credential ID, without its secret."""


class ExternalTokenIdentity(Dto):
    """The verified identity of one OAuth request, without changing web-account state."""

    account: AccountSummary
    """The linked account, or the synthetic provider/subject caller."""
    groups: frozenset[str]
    """Groups from this signed ID token, mapped with the provider's group prefix."""
    linked: bool
    """Whether this caller must still have its linked account in the repository."""
    provider: str | None = None
    """The provider whose role rules apply (the account's origin's)."""
    roles: frozenset[str] = frozenset()
    """Role claim values from this signed ID token."""

    @property
    def memberships(self) -> Memberships:
        """What role rules can match about this caller.

        Returns:
            Its provider, groups and roles.
        """
        return Memberships(provider=self.provider, groups=self.groups, roles=self.roles)


class SetupState(Dto):
    """Whether the instance still waits for its first admin."""

    setup_required: bool
    """`true` while no account exists: the first admin must be created before anyone signs in."""


class CreateFirstAdminCommand(Dto):
    """The first admin's credentials. The password is a ``SecretStr``: never shown in a repr."""

    username: str = Field(description=USERNAME_DESCRIPTION)
    """Login name of the first admin; its schema description is ``USERNAME_DESCRIPTION``."""
    password: SecretStr = Field(
        min_length=MIN_PASSWORD_LENGTH,
        max_length=MAX_PASSWORD_LENGTH,
        description=f"Password of the first admin, {NEW_PASSWORD_DESCRIPTION}",
    )
    """Password of the first admin; its schema description names the length limits."""


class AuthenticateQuery(Dto):
    """A username and password to check."""

    username: str = Field(max_length=4 * MAX_USERNAME_LENGTH)  # cap the input before normalising
    """Login name of the account, compared case-insensitively."""
    password: SecretStr = Field(max_length=MAX_PASSWORD_LENGTH)
    """Password of the account."""


class LoginForTokenCommand(LibrarySelection):
    """Credentials exchanged for an API token (the CLI's login); ``name`` labels the token."""

    username: str = Field(max_length=4 * MAX_USERNAME_LENGTH)
    """Login name of the account, compared case-insensitively."""
    password: SecretStr = Field(max_length=MAX_PASSWORD_LENGTH)
    """Password of the account."""
    name: str = Field(max_length=MAX_TOKEN_NAME_INPUT, description=TOKEN_NAME_DESCRIPTION)
    """Label of the new token; its schema description is ``TOKEN_NAME_DESCRIPTION``."""
    expires_at: AwareDatetime | None = None
    """When the token stops working (in the future, with a timezone); omit it for no expiry."""


class ChangePasswordCommand(Dto):
    """A signed-in person's own password change: the current password, then the new one."""

    current_password: SecretStr = Field(max_length=MAX_PASSWORD_LENGTH)
    """The account's password now; a wrong one is refused with `wrong_password` (403) and
    counts against the sign-in throttle like a failed sign-in."""
    new_password: SecretStr = Field(
        min_length=MIN_PASSWORD_LENGTH,
        max_length=MAX_PASSWORD_LENGTH,
        description=f"The new password, {NEW_PASSWORD_DESCRIPTION}",
    )
    """The new password; its schema description names the length limits (those of the setup)."""


class SessionGrant(Dto):
    """A new session. ``token`` is the only copy of the secret; hand it to the browser."""

    token: SecretStr
    """The session's secret, handed to the browser as the session cookie (never sent as JSON)."""
    account: AccountSummary
    """The account now signed in."""
    max_age: int
    """Seconds until the session cannot be used any more, even if never idle."""
