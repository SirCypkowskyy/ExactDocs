"""Accounts: who may sign in, with which role."""

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import exists, insert, literal, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncEngine

from exactdocs.identity.adapters.driven.sqlite._account_rows import account_values, as_account
from exactdocs.identity.adapters.driven.sqlite._stamps import to_stamp
from exactdocs.identity.adapters.driven.sqlite._tables import accounts
from exactdocs.identity.models import Account, AccountId, Role, Username


@dataclass(frozen=True, slots=True, kw_only=True)
class SqliteAccountRepository:
    """Implements ``ports.driven.AccountRepository`` with SQLAlchemy Core on SQLite."""

    engine: AsyncEngine
    """The database engine."""

    async def add_first(self, account: Account) -> bool:
        """Store the account only if the table is empty, in one statement under a write lock.

        Args:
            account: The first account.

        Returns:
            ``True`` when it was stored, ``False`` when an account already exists.
        """
        values = {
            "id": account.id,
            "username": account.username.value,
            "password_hash": account.password_hash,
            "role": account.role.value,
            "created_at": account.created_at.isoformat(),
        }
        guarded = select(*(literal(v) for v in values.values())).where(
            ~exists(select(accounts.c.id))
        )
        # preserve_rowcount: an INSERT's rowcount is only kept on request (psycopg reports -1).
        statement = (
            insert(accounts)
            .from_select(list(values), guarded)
            .execution_options(preserve_rowcount=True)
        )
        # BEGIN IMMEDIATE: a concurrent writer waits, then sees the row and inserts nothing.
        async with self.engine.connect() as connection:
            await connection.execution_options(begin_immediate=True)
            async with connection.begin():
                result = await connection.execute(statement)
        return result.rowcount == 1

    async def add(self, account: Account) -> bool:
        """Store a further account; the unique username column refuses a taken name atomically.

        Args:
            account: The new account.

        Returns:
            ``True`` when it was stored, ``False`` when another account has the username.
        """
        try:
            async with self.engine.begin() as connection:
                await connection.execute(insert(accounts).values(account_values(account)))
        except IntegrityError:
            return False
        return True

    async def list_all(self) -> list[Account]:
        """Return every account, oldest first (then by username).

        Returns:
            The accounts.
        """
        # `created_at` is ISO 8601 with its offset, as the account had it: sorted in Python, by
        # instant, not as text.
        async with self.engine.connect() as connection:
            rows = (await connection.execute(select(accounts))).all()
        return sorted(map(as_account, rows), key=lambda a: (a.created_at, a.username.value))

    async def set_disabled_at(self, account_id: AccountId, disabled_at: datetime | None) -> bool:
        """Disable or enable the account, never disabling the last enabled admin.

        A ``begin_immediate`` transaction (SQLite's write lock; on PostgreSQL the shared writers'
        lock) makes the check and the change one step, so concurrent disables cannot both pass.

        Args:
            account_id: The account's id.
            disabled_at: When it was disabled, or ``None`` to enable it.

        Returns:
            ``False`` when disabling was refused to keep an enabled admin, else ``True``.
        """
        stamp = None if disabled_at is None else to_stamp(disabled_at)
        change = update(accounts).where(accounts.c.id == account_id).values(disabled_at=stamp)
        enabled_admins = select(accounts.c.id).where(
            accounts.c.role == Role.ADMIN.value, accounts.c.disabled_at.is_(None)
        )
        async with self.engine.execution_options(begin_immediate=True).begin() as connection:
            if disabled_at is not None:
                admins = set((await connection.execute(enabled_admins)).scalars())
                if admins == {account_id}:
                    return False
            await connection.execute(change)
        return True

    async def get(self, username: Username) -> Account | None:
        """Return the account with this username, or ``None``.

        Args:
            username: The normalized username.

        Returns:
            The account, or ``None``.
        """
        query = select(accounts).where(accounts.c.username == username.value)
        async with self.engine.connect() as connection:
            row = (await connection.execute(query)).first()
        return None if row is None else as_account(row)

    async def get_by_id(self, account_id: AccountId) -> Account | None:
        """Return the account with this id, or ``None``.

        Args:
            account_id: The account's id.

        Returns:
            The account, or ``None``.
        """
        async with self.engine.connect() as connection:
            row = (
                await connection.execute(select(accounts).where(accounts.c.id == account_id))
            ).first()
        return None if row is None else as_account(row)

    async def set_password_hash(self, account_id: AccountId, password_hash: str) -> None:
        """Replace the account's password hash.

        Args:
            account_id: The account's id.
            password_hash: The new encoded hash.
        """
        statement = (
            update(accounts).where(accounts.c.id == account_id).values(password_hash=password_hash)
        )
        async with self.engine.begin() as connection:
            await connection.execute(statement)

    async def any_exists(self) -> bool:
        """Return whether at least one account exists.

        Returns:
            ``True`` once an account exists.
        """
        async with self.engine.connect() as connection:
            return bool((await connection.execute(select(exists(select(accounts.c.id))))).scalar())

    async def record_activity(self, account_id: AccountId, hour: datetime) -> None:
        """Move the account's ``last_active_at`` forward to ``hour``, never back, in one UPDATE.

        Args:
            account_id: The account's id.
            hour: The hour it was active.
        """
        stamp = to_stamp(hour)
        statement = (
            update(accounts)
            .where(
                accounts.c.id == account_id,
                or_(accounts.c.last_active_at.is_(None), accounts.c.last_active_at < stamp),
            )
            .values(last_active_at=stamp)
        )
        async with self.engine.begin() as connection:
            await connection.execute(statement)
