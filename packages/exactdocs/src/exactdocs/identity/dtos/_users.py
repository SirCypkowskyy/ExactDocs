"""What an operator does with users: the users list, creating, disabling, password resets."""

from datetime import datetime
from typing import Annotated, Literal, Self

from pydantic import (
    Field,
    SecretStr,
    StringConstraints,
    WithJsonSchema,
    model_validator,
)

from exactdocs.identity.constants import (
    LOCAL_SIGN_IN,
    MAX_PASSWORD_LENGTH,
    MAX_USERNAME_LENGTH,
    MIN_PASSWORD_LENGTH,
    NEW_PASSWORD_DESCRIPTION,
    NEW_USERNAME_DESCRIPTION,
    USER_SORT_FIELDS,
)
from exactdocs.identity.dtos._accounts import AccountSummary
from exactdocs.identity.dtos._base import Dto, PageQuery
from exactdocs.identity.models import (
    Account,
    Role,
    activity_hour,
)
from exactdocs_kernel import (
    MAX_NAME,
    Page,
    sort_schema,
)

type UserSort = Annotated[
    str, StringConstraints(max_length=MAX_NAME), WithJsonSchema(sort_schema(USER_SORT_FIELDS))
]
"""A sort of accounts as a request names it, by a field of ``USER_SORT_FIELDS``. The value stays
the text that was sent, and the use case answers an unknown field with a 422."""


class _OneAccount(Dto):
    """Names one existing account, by exactly one of its id and its username."""

    id: str | None = None
    """The account's id (the users page names accounts this way)."""
    username: str | None = None
    """Login name of the account, compared case-insensitively (the command line's way)."""

    @model_validator(mode="after")
    def _exactly_one(self) -> Self:
        """Check that exactly one of ``id`` and ``username`` is given.

        Returns:
            The command, unchanged.

        Raises:
            ValueError: Neither or both are given.
        """
        if (self.id is None) == (self.username is None):
            message = "give exactly one of id and username"
            raise ValueError(message)
        return self


class ResetPasswordCommand(_OneAccount):
    """A new password for an existing account (the operator's recovery path)."""

    password: SecretStr = Field(
        min_length=MIN_PASSWORD_LENGTH,
        max_length=MAX_PASSWORD_LENGTH,
        description=f"The new password, {NEW_PASSWORD_DESCRIPTION}",
    )
    """The new password; its schema description names the length limits."""


class NewPassword(Dto):
    """A new password an operator sets for an account on the users page."""

    password: SecretStr = Field(
        min_length=MIN_PASSWORD_LENGTH,
        max_length=MAX_PASSWORD_LENGTH,
        description=f"The new password, {NEW_PASSWORD_DESCRIPTION}",
    )
    """The new password; its schema description names the length limits."""


class SetUserDisabledCommand(_OneAccount):
    """Disable an account (it is locked out at once) or enable it again."""

    disabled: bool
    """`true` to disable the account, `false` to let it sign in again."""


class CreateUserCommand(Dto):
    """A new local account, created by an operator. There is no self-signup."""

    username: str = Field(max_length=4 * MAX_USERNAME_LENGTH, description=NEW_USERNAME_DESCRIPTION)
    """Login name of the new account; its schema description is ``NEW_USERNAME_DESCRIPTION``."""
    password: SecretStr = Field(
        min_length=MIN_PASSWORD_LENGTH,
        max_length=MAX_PASSWORD_LENGTH,
        description=f"Password of the new account, {NEW_PASSWORD_DESCRIPTION}",
    )
    """Password of the new account; its schema description names the length limits."""
    role: Role = Role.USER
    """`user` (the default) signs in and uses the instance; `admin` also manages accounts."""


class UserSummary(AccountSummary):
    """An account as an operator sees it on the users page."""

    created_at: datetime
    """When the account was created."""
    disabled: bool
    """`true` while the account is disabled: it cannot sign in, and its sessions and tokens are
    refused."""
    provider: str | None = None
    """The sign-in provider the account signs in through; `null` for a local account (password).
    An account created through a provider keeps that provider here."""
    groups: list[str] = Field(default_factory=list)
    """The account's groups at its identity provider, as of its latest sign-in or revalidation
    (with the provider's `group_prefix`); empty for a local account."""
    last_active_at: datetime | None = None
    """The hour (UTC, minutes always zero) of the account's latest sign-in or request with one
    of its sessions or API tokens; `null` while it has not been active since this was recorded."""
    token_count: int = 0
    """How many API tokens the account holds that have not expired."""
    rules: list[str] = Field(default_factory=list)
    """The IDs of the role rules that match the account (`GET /role-rules`): an `admin` without
    an `instance_admin` rule among them was made admin directly."""

    @classmethod
    def from_model(
        cls,
        account: Account,
        *,
        provider: str | None = None,
        groups: list[str] | None = None,
        token_count: int = 0,
        rules: list[str] | None = None,
    ) -> Self:
        """Map a domain entity to its boundary representation.

        Args:
            account: The account.
            provider: The provider of an external account.
            groups: The groups of an external account.
            token_count: How many live API tokens the account holds.
            rules: The IDs of the role rules that match it.

        Returns:
            Its summary, with when it was created, whether it is disabled, where it signs in,
            when it was last active (to the hour), how many tokens it holds and its rules.
        """
        active = account.last_active_at
        return cls(
            id=account.id,
            username=account.username.value,
            role=account.role,
            has_password=not account.is_external,
            created_at=account.created_at,
            disabled=account.is_disabled,
            provider=provider,
            groups=groups or [],
            last_active_at=None if active is None else activity_hour(active),
            token_count=token_count,
            rules=rules or [],
        )


class UserListQuery(PageQuery):
    """How the users list is filtered, sorted and paged."""

    sort: UserSort | None = Field(
        default=None,
        description=(
            "The sort field; prefix `-` for descending. "
            "Default: `created_at`. An unknown field is a 422."
        ),
    )
    """The sort field; its schema lists each field of ``USER_SORT_FIELDS``."""
    role: list[Role] | None = Field(
        default=None, description="Only accounts with one of these roles; repeat for several."
    )
    """Only accounts with one of these roles."""
    disabled: bool | None = None
    """`true`: only disabled accounts; `false`: only enabled ones."""
    provider: list[Annotated[str, Field(max_length=MAX_NAME)]] | None = Field(
        default=None,
        description=(
            f"Only accounts that sign in through one of these: `{LOCAL_SIGN_IN}` for a local "
            "account, else the provider's name, as `provider` shows it (the provider the account "
            "was created through); repeat for several."
        ),
    )
    """Only accounts with one of these sign-in providers (``LOCAL_SIGN_IN`` for a local one)."""


class UserList(Dto):
    """A page of the accounts, oldest first unless sorted otherwise."""

    users: list[UserSummary]
    """The accounts of this page."""
    next_cursor: str | None
    """Pass as `cursor` to get the next page; null on the last page."""
    total: int
    """How many accounts match the filters, across every page."""

    @classmethod
    def from_page(cls, page: Page[UserSummary]) -> Self:
        """Wrap a page of accounts.

        Args:
            page: The accounts and the cursor of the next page.

        Returns:
            The page at the boundary.
        """
        return cls(users=list(page.items), next_cursor=page.next_cursor, total=page.total or 0)


ThrottleReset = Literal["cleared", "busy", "failed"]
"""What became of a username's sign-in throttle count and remembered sign-ins when its password
was reset."""


class PasswordReset(Dto):
    """The outcome of a password reset: the password, sessions and tokens are always done."""

    account: AccountSummary
    """The account whose password changed, with its stored (normalised) username."""
    throttle: ThrottleReset
    """What became of the username's sign-in throttle count and of the addresses the throttle
    remembers for it: ``cleared`` (both are gone, or there were none), ``busy`` (the throttle
    could not take its turn in time, so the count stays until it is waited out, or the addresses
    go on skipping the username's count until they are forgotten) or ``failed`` (another error;
    either may stay). The worse of the two is reported. Running the reset again is safe in
    either case."""
