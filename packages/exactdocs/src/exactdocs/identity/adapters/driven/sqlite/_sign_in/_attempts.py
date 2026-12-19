"""Sign-in attempts in flight with a provider, until its callback."""

from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import delete, insert
from sqlalchemy.ext.asyncio import AsyncEngine

from exactdocs.identity.adapters.driven.sqlite._stamps import to_stamp
from exactdocs.identity.adapters.driven.sqlite._tables import sign_in_attempts
from exactdocs.identity.models import SignInAttempt


@dataclass(frozen=True, slots=True, kw_only=True)
class SqliteSignInAttemptRepository:
    """Implements ``ports.driven.SignInAttemptRepository`` (SQLite and PostgreSQL).

    In the database, not in a process's memory: the callback may reach another process.
    """

    engine: AsyncEngine
    """The database engine."""

    async def add(self, attempt: SignInAttempt, *, expired_before: datetime) -> None:
        """Store a new attempt, pruning the expired ones in the same transaction.

        Args:
            attempt: The attempt.
            expired_before: Attempts started before this are deleted.
        """
        values = {
            "binding_hash": attempt.binding_hash,
            "provider": attempt.provider,
            "state": attempt.state,
            "nonce": attempt.nonce,
            "code_verifier": attempt.code_verifier,
            "return_to": attempt.return_to,
            "created_at": to_stamp(attempt.created_at),
            "link_session_hash": attempt.link_session_hash,
        }
        stale = delete(sign_in_attempts).where(
            sign_in_attempts.c.created_at < to_stamp(expired_before)
        )
        async with self.engine.begin() as connection:
            await connection.execute(stale)
            await connection.execute(insert(sign_in_attempts).values(values))

    async def take(self, binding_hash: str) -> SignInAttempt | None:
        """Delete the attempt and return it, in one statement (``DELETE ... RETURNING``).

        Args:
            binding_hash: The hash of the browser's binding value.

        Returns:
            The attempt, or ``None`` when no row was deleted.
        """
        statement = (
            delete(sign_in_attempts)
            .where(sign_in_attempts.c.binding_hash == binding_hash)
            .returning(*sign_in_attempts.c)
        )
        async with self.engine.begin() as connection:
            row = (await connection.execute(statement)).first()
        if row is None:
            return None
        return SignInAttempt(
            binding_hash=row.binding_hash,
            provider=row.provider,
            state=row.state,
            nonce=row.nonce,
            code_verifier=row.code_verifier,
            return_to=row.return_to,
            created_at=datetime.fromisoformat(row.created_at),
            link_session_hash=row.link_session_hash,
        )
