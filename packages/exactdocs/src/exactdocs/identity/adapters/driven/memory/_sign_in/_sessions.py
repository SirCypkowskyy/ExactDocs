"""Browser sessions, by token hash."""

from dataclasses import dataclass, field, replace
from datetime import datetime

from exactdocs.identity.models import AccountId, Session


@dataclass(frozen=True, slots=True, kw_only=True)
class InMemorySessionRepository:
    """Implements ``ports.driven.SessionRepository``. For tests."""

    sessions: dict[str, Session] = field(default_factory=dict)
    """The sessions, by token hash."""

    async def add(self, session: Session) -> None:
        """Store a new session.

        Args:
            session: The session.
        """
        self.sessions[session.token_hash] = session

    async def get(self, token_hash: str) -> Session | None:
        """Return the session with this token hash, or ``None``.

        Args:
            token_hash: The hash of the session token.

        Returns:
            The session, or ``None``.
        """
        return self.sessions.get(token_hash)

    async def touch(self, token_hash: str, at: datetime) -> None:
        """Record that the session was used at ``at``.

        Args:
            token_hash: The hash of the session token.
            at: When it was used.
        """
        if (session := self.sessions.get(token_hash)) is not None:
            self.sessions[token_hash] = replace(session, last_used_at=at)

    async def delete(self, token_hash: str) -> None:
        """Remove the session.

        Args:
            token_hash: The hash of the session token.
        """
        self.sessions.pop(token_hash, None)

    async def delete_for_account(self, account_id: AccountId) -> None:
        """Remove every session of the account.

        Args:
            account_id: The account's id.
        """
        for token_hash in [h for h, s in self.sessions.items() if s.account_id == account_id]:
            del self.sessions[token_hash]

    async def delete_others(self, account_id: AccountId, *, keep: str | None) -> None:
        """Remove every session of the account but the one with the token hash ``keep``.

        Args:
            account_id: The account's id.
            keep: The hash of the session token that stays; ``None`` removes them all.
        """
        for token_hash in [
            h for h, s in self.sessions.items() if s.account_id == account_id and h != keep
        ]:
            del self.sessions[token_hash]

    async def delete_expired(self, *, idle_before: datetime, created_before: datetime) -> None:
        """Remove sessions last used before ``idle_before`` or created before ``created_before``.

        Args:
            idle_before: Idle deadline: sessions last used before it go.
            created_before: Absolute deadline: sessions created before it go.
        """
        for token_hash in [
            h
            for h, s in self.sessions.items()
            if s.last_used_at < idle_before or s.created_at < created_before
        ]:
            del self.sessions[token_hash]
