"""API tokens: their hashes, owners, expiry and libraries."""

import json
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import delete, func, insert, or_, select, update
from sqlalchemy.engine import Row
from sqlalchemy.ext.asyncio import AsyncEngine

from exactdocs.identity.adapters.driven.sqlite._stamps import from_optional_stamp, to_stamp
from exactdocs.identity.adapters.driven.sqlite._tables import api_tokens
from exactdocs.identity.models import AccountId, ApiToken


@dataclass(frozen=True, slots=True, kw_only=True)
class SqliteTokenRepository:
    """Implements ``ports.driven.TokenRepository`` with SQLAlchemy Core on SQLite."""

    engine: AsyncEngine
    """The database engine."""

    async def add(self, token: ApiToken) -> None:
        """Store a new token.

        Args:
            token: The token.
        """
        values = {
            "id": token.id,
            "account_id": token.account_id,
            "name": token.name,
            "token_hash": token.token_hash,
            "prefix": token.prefix,
            "created_at": to_stamp(token.created_at),
            "expires_at": None if token.expires_at is None else to_stamp(token.expires_at),
            "last_used_at": None if token.last_used_at is None else to_stamp(token.last_used_at),
            "library_ids": None
            if token.library_ids is None
            else json.dumps(sorted(token.library_ids)),
        }
        async with self.engine.begin() as connection:
            await connection.execute(insert(api_tokens).values(values))

    async def get(self, token_hash: str) -> ApiToken | None:
        """Return the token with this hash, or ``None``.

        Args:
            token_hash: The hash of the token's secret.

        Returns:
            The token, or ``None``.
        """
        query = select(api_tokens).where(api_tokens.c.token_hash == token_hash)
        async with self.engine.connect() as connection:
            row = (await connection.execute(query)).first()
        return None if row is None else _token(row)

    async def list_for_account(self, account_id: AccountId) -> list[ApiToken]:
        """Return the account's tokens, newest first.

        Args:
            account_id: The account's id.

        Returns:
            The tokens, newest first.
        """
        query = (
            select(api_tokens)
            .where(api_tokens.c.account_id == account_id)
            .order_by(api_tokens.c.created_at.desc(), api_tokens.c.id.desc())
        )
        async with self.engine.connect() as connection:
            return [_token(row) for row in await connection.execute(query)]

    async def list_all(self) -> list[ApiToken]:
        """Return every account's tokens, newest first.

        Returns:
            The tokens, newest first.
        """
        query = select(api_tokens).order_by(api_tokens.c.created_at.desc(), api_tokens.c.id.desc())
        async with self.engine.connect() as connection:
            return [_token(row) for row in await connection.execute(query)]

    async def count_by_account(self, now: datetime) -> Mapping[AccountId, int]:
        """Count each account's tokens that have not expired at ``now``, in one grouped query.

        Args:
            now: The current time.

        Returns:
            The count per account; an account without a live token is absent.
        """
        query = (
            select(api_tokens.c.account_id, func.count())
            .where(or_(api_tokens.c.expires_at.is_(None), api_tokens.c.expires_at > to_stamp(now)))
            .group_by(api_tokens.c.account_id)
        )
        async with self.engine.connect() as connection:
            rows = (await connection.execute(query)).all()
        return {AccountId(account_id): count for account_id, count in rows}

    async def touch(self, token_hash: str, at: datetime) -> None:
        """Record that the token was used at ``at``.

        Args:
            token_hash: The hash of the token's secret.
            at: When it was used.
        """
        statement = (
            update(api_tokens)
            .where(api_tokens.c.token_hash == token_hash)
            .values(last_used_at=to_stamp(at))
        )
        async with self.engine.begin() as connection:
            await connection.execute(statement)

    async def delete(self, account_id: AccountId, token_id: str) -> bool:
        """Remove the account's token with this id; ``False`` when there is none.

        Args:
            account_id: The owner's id.
            token_id: The token's id.

        Returns:
            ``True`` when a token was removed, ``False`` when the account has none by this id.
        """
        statement = delete(api_tokens).where(
            api_tokens.c.id == token_id, api_tokens.c.account_id == account_id
        )
        async with self.engine.begin() as connection:
            result = await connection.execute(statement)
        return result.rowcount == 1

    async def delete_for_account(self, account_id: AccountId) -> None:
        """Remove every token of the account.

        Args:
            account_id: The account's id.
        """
        async with self.engine.begin() as connection:
            await connection.execute(
                delete(api_tokens).where(api_tokens.c.account_id == account_id)
            )

    async def delete_expired(self, now: datetime) -> None:
        """Remove the tokens whose expiry is at or before ``now``.

        Args:
            now: The current time.
        """
        statement = delete(api_tokens).where(api_tokens.c.expires_at <= to_stamp(now))
        async with self.engine.begin() as connection:
            await connection.execute(statement)


def _token(row: Row[Any]) -> ApiToken:
    """Map an ``api_tokens`` row to its entity.

    Args:
        row: The row.

    Returns:
        The token.
    """
    return ApiToken(
        id=row.id,
        account_id=AccountId(row.account_id),
        name=row.name,
        token_hash=row.token_hash,
        prefix=row.prefix,
        created_at=datetime.fromisoformat(row.created_at),
        expires_at=from_optional_stamp(row.expires_at),
        last_used_at=from_optional_stamp(row.last_used_at),
        library_ids=None if row.library_ids is None else frozenset(json.loads(row.library_ids)),
    )
