"""Accounts, by username."""

from collections.abc import MutableMapping
from dataclasses import dataclass, field, replace
from datetime import datetime

from exactdocs.identity.models import Account, AccountId, Role, Username, keeps_an_enabled_admin


@dataclass(frozen=True, slots=True, kw_only=True)
class InMemoryAccountRepository:
    """Implements ``ports.driven.AccountRepository``. For tests."""

    accounts: MutableMapping[Username, Account] = field(default_factory=dict)
    """The accounts, by username."""

    async def add_first(self, account: Account) -> bool:
        """Store the account only if no account exists yet.

        Args:
            account: The first account.

        Returns:
            ``True`` when it was stored, ``False`` when an account already exists.
        """
        if self.accounts:
            return False
        self.accounts[account.username] = account
        return True

    async def add(self, account: Account) -> bool:
        """Store a further account, unless its username is taken.

        Args:
            account: The new account.

        Returns:
            ``True`` when it was stored, ``False`` when another account has the username.
        """
        if account.username in self.accounts:
            return False
        self.accounts[account.username] = account
        return True

    async def list_all(self) -> list[Account]:
        """Return every account, oldest first (then by username).

        Returns:
            The accounts.
        """
        return sorted(self.accounts.values(), key=lambda a: (a.created_at, a.username.value))

    async def set_disabled_at(self, account_id: AccountId, disabled_at: datetime | None) -> bool:
        """Disable or enable the account, never disabling the last enabled admin.

        Args:
            account_id: The account's id.
            disabled_at: When it was disabled, or ``None`` to enable it.

        Returns:
            ``False`` when disabling was refused to keep an enabled admin, else ``True``.
        """
        account = await self.get_by_id(account_id)
        if account is None:
            return True
        if (
            disabled_at is not None
            and account.is_operator
            and not account.is_disabled
            and not keeps_an_enabled_admin(self.accounts.values(), {account_id: Role.USER})
        ):
            return False
        self.accounts[account.username] = replace(account, disabled_at=disabled_at)
        return True

    async def get(self, username: Username) -> Account | None:
        """Return the account with this username, or ``None``.

        Args:
            username: The normalized username.

        Returns:
            The account, or ``None``.
        """
        return self.accounts.get(username)

    async def get_by_id(self, account_id: AccountId) -> Account | None:
        """Return the account with this id, or ``None``.

        Args:
            account_id: The account's id.

        Returns:
            The account, or ``None``.
        """
        return next((a for a in self.accounts.values() if a.id == account_id), None)

    async def set_password_hash(self, account_id: AccountId, password_hash: str) -> None:
        """Replace the account's password hash.

        Args:
            account_id: The account's id.
            password_hash: The new encoded hash.
        """
        account = await self.get_by_id(account_id)
        if account is not None:
            self.accounts[account.username] = replace(account, password_hash=password_hash)

    async def any_exists(self) -> bool:
        """Return whether at least one account exists.

        Returns:
            ``True`` once an account exists.
        """
        return bool(self.accounts)

    async def record_activity(self, account_id: AccountId, hour: datetime) -> None:
        """Move the account's ``last_active_at`` forward to ``hour``, never back.

        Args:
            account_id: The account's id.
            hour: The hour it was active.
        """
        account = await self.get_by_id(account_id)
        if account is not None and (
            account.last_active_at is None or account.last_active_at < hour
        ):
            self.accounts[account.username] = replace(account, last_active_at=hour)
