"""API tokens, by the hash of their secret."""

from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from datetime import datetime

from exactdocs.identity.models import AccountId, ApiToken


@dataclass(frozen=True, slots=True, kw_only=True)
class InMemoryTokenRepository:
    """Implements ``ports.driven.TokenRepository``. For tests."""

    tokens: dict[str, ApiToken] = field(default_factory=dict)
    """The tokens, by the hash of their secret."""

    async def add(self, token: ApiToken) -> None:
        """Store a new token.

        Args:
            token: The token.
        """
        self.tokens[token.token_hash] = token

    async def get(self, token_hash: str) -> ApiToken | None:
        """Return the token with this hash, or ``None``.

        Args:
            token_hash: The hash of the token's secret.

        Returns:
            The token, or ``None``.
        """
        return self.tokens.get(token_hash)

    async def list_for_account(self, account_id: AccountId) -> list[ApiToken]:
        """Return the account's tokens, newest first.

        Args:
            account_id: The account's id.

        Returns:
            The tokens, newest first.
        """
        own = [t for t in self.tokens.values() if t.account_id == account_id]
        return sorted(own, key=lambda t: (t.created_at, t.id), reverse=True)

    async def list_all(self) -> list[ApiToken]:
        """Return every account's tokens, newest first.

        Returns:
            The tokens, newest first.
        """
        return sorted(self.tokens.values(), key=lambda t: (t.created_at, t.id), reverse=True)

    async def count_by_account(self, now: datetime) -> Mapping[AccountId, int]:
        """Count each account's tokens that have not expired at ``now``.

        Args:
            now: The current time.

        Returns:
            The count per account; an account without a live token is absent.
        """
        return Counter(t.account_id for t in self.tokens.values() if not t.is_expired(now))

    async def touch(self, token_hash: str, at: datetime) -> None:
        """Record that the token was used at ``at``.

        Args:
            token_hash: The hash of the token's secret.
            at: When it was used.
        """
        if (token := self.tokens.get(token_hash)) is not None:
            self.tokens[token_hash] = replace(token, last_used_at=at)

    async def delete(self, account_id: AccountId, token_id: str) -> bool:
        """Remove the account's token with this id; ``False`` when there is none.

        Args:
            account_id: The owner's id.
            token_id: The token's id.

        Returns:
            ``True`` when a token was removed, ``False`` when the account has none by this id.
        """
        for token_hash, token in self.tokens.items():
            if token.id == token_id and token.account_id == account_id:
                del self.tokens[token_hash]
                return True
        return False

    async def delete_for_account(self, account_id: AccountId) -> None:
        """Remove every token of the account.

        Args:
            account_id: The account's id.
        """
        for token_hash in [h for h, t in self.tokens.items() if t.account_id == account_id]:
            del self.tokens[token_hash]

    async def delete_expired(self, now: datetime) -> None:
        """Remove the tokens whose expiry is at or before ``now``.

        Args:
            now: The current time.
        """
        for token_hash in [h for h, t in self.tokens.items() if t.is_expired(now)]:
            del self.tokens[token_hash]
