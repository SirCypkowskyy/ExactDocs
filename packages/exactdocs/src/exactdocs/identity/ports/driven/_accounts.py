"""Accounts, password hashing, API tokens and interface preferences."""

from collections.abc import Collection, Mapping, Sequence
from datetime import datetime
from typing import Protocol

from exactdocs.identity.models import Account, AccountId, ApiToken, Preferences, Username


class AccountRepository(Protocol):
    """Persistence for accounts."""

    async def add_first(self, account: Account) -> bool:
        """Store the account only if no account exists yet; ``False`` when one already does.

        Must be atomic: two concurrent calls store at most one account.

        Args:
            account: The first account.

        Returns:
            ``True`` when it was stored, ``False`` when an account already exists.
        """
        ...

    async def add(self, account: Account) -> bool:
        """Store a further account; ``False`` when its username is taken.

        Must be atomic: of two concurrent calls with the same username, at most one stores it.

        Args:
            account: The new account.

        Returns:
            ``True`` when it was stored, ``False`` when another account has the username.
        """
        ...

    async def list_all(self) -> Sequence[Account]:
        """Return every account, oldest first (then by username).

        Returns:
            The accounts.
        """
        ...

    async def set_disabled_at(self, account_id: AccountId, disabled_at: datetime | None) -> bool:
        """Disable the account from ``disabled_at`` on, or enable it again with ``None``.

        Disabling never leaves the instance without an enabled admin: it is refused (``False``)
        when the account is the last one. The check and the change are one atomic step, so two
        admins disabled at the same time cannot both go.

        Args:
            account_id: The account's id.
            disabled_at: When it was disabled, or ``None`` to enable it.

        Returns:
            ``False`` when disabling was refused to keep an enabled admin, else ``True``.
        """
        ...

    async def get(self, username: Username) -> Account | None:
        """Return the account with this username, or ``None``.

        Args:
            username: The normalized username.

        Returns:
            The account, or ``None``.
        """
        ...

    async def get_by_id(self, account_id: AccountId) -> Account | None:
        """Return the account with this id, or ``None``.

        Args:
            account_id: The account's id.

        Returns:
            The account, or ``None``.
        """
        ...

    async def set_password_hash(self, account_id: AccountId, password_hash: str) -> None:
        """Replace the account's password hash.

        Args:
            account_id: The account's id.
            password_hash: The new encoded hash.
        """
        ...

    async def any_exists(self) -> bool:
        """Return whether at least one account exists.

        Returns:
            ``True`` once an account exists.
        """
        ...

    async def record_activity(self, account_id: AccountId, hour: datetime) -> None:
        """Move the account's ``last_active_at`` forward to ``hour``, never back.

        One conditional write: a later hour recorded meanwhile (another process) stays.

        Args:
            account_id: The account's id.
            hour: The hour it was active (``activity_hour``).
        """
        ...


class TokenRepository(Protocol):
    """Persistence for API tokens, keyed by token hash."""

    async def add(self, token: ApiToken) -> None:
        """Store a new token.

        Args:
            token: The token.
        """
        ...

    async def get(self, token_hash: str) -> ApiToken | None:
        """Return the token with this hash, or ``None``.

        Args:
            token_hash: The hash of the token's secret.

        Returns:
            The token, or ``None``.
        """
        ...

    async def list_for_account(self, account_id: AccountId) -> list[ApiToken]:
        """Return the account's tokens, newest first.

        Args:
            account_id: The account's id.

        Returns:
            The tokens, newest first.
        """
        ...

    async def list_all(self) -> list[ApiToken]:
        """Return every account's tokens, expired ones not yet removed included, newest first.

        Returns:
            The tokens, newest first.
        """
        ...

    async def count_by_account(self, now: datetime) -> Mapping[AccountId, int]:
        """Count each account's tokens that have not expired at ``now``, in one query.

        Args:
            now: The current time.

        Returns:
            The count per account; an account without a live token is absent.
        """
        ...

    async def touch(self, token_hash: str, at: datetime) -> None:
        """Record that the token was used at ``at``.

        Args:
            token_hash: The hash of the token's secret.
            at: When it was used.
        """
        ...

    async def delete(self, account_id: AccountId, token_id: str) -> bool:
        """Remove the account's token with this id; ``False`` when there is none.

        Args:
            account_id: The owner's id.
            token_id: The token's id.

        Returns:
            ``True`` when a token was removed, ``False`` when the account has none by this id.
        """
        ...

    async def delete_for_account(self, account_id: AccountId) -> None:
        """Remove every token of the account.

        Args:
            account_id: The account's id.
        """
        ...

    async def delete_expired(self, now: datetime) -> None:
        """Remove the tokens whose expiry is at or before ``now``.

        Args:
            now: The current time.
        """
        ...


class PasswordHasher(Protocol):
    """A memory-hard, salted password KDF. Hashes are self-describing strings."""

    async def hash(self, password: str) -> str:
        """Return the encoded hash of ``password`` (a fresh salt every call).

        Args:
            password: The password.

        Returns:
            The encoded hash, with its parameters and salt.
        """
        ...

    async def verify(self, password_hash: str, password: str) -> bool:
        """Return whether ``password`` matches the hash, in constant time.

        Args:
            password_hash: An encoded hash made by ``hash``.
            password: The password to check.

        Returns:
            ``True`` when the password matches.
        """
        ...


class PreferencesRepository(Protocol):
    """The interface preferences of each account."""

    async def get(self, account_id: AccountId) -> Preferences | None:
        """Return the preferences an account saved, or ``None`` when it never saved any.

        Args:
            account_id: The account.

        Returns:
            Its preferences, or ``None``.
        """
        ...

    async def put(self, account_id: AccountId, preferences: Preferences) -> None:
        """Save an account's preferences, replacing the ones it had.

        Args:
            account_id: The account, which exists.
            preferences: Its new preferences.
        """
        ...

    async def opted_in(self, account_ids: Collection[AccountId]) -> frozenset[AccountId]:
        """Return the accounts among these that agreed to be on the people leaderboard (#510).

        Args:
            account_ids: The accounts to ask about.

        Returns:
            Those whose saved preferences say ``leaderboard_opt_in``; one that never saved any
            has not agreed.
        """
        ...
