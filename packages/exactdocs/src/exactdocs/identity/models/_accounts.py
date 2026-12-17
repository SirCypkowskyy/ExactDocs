"""Accounts and the credentials that act as them: sessions and API tokens."""

import hashlib
import unicodedata
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from typing import NewType

from exactdocs.identity.constants import (
    ABSOLUTE_TIMEOUT,
    IDLE_TIMEOUT,
    MAX_TOKEN_NAME_LENGTH,
    MAX_USERNAME_LENGTH,
)
from exactdocs.identity.errors import InvalidTokenNameError, InvalidUsernameError

AccountId = NewType("AccountId", str)


class Role(StrEnum):
    """What an account may do on the instance (library roles are another matter, E12-05).

    ``admin`` is an operator: besides everything a user does, it manages the local accounts.
    The first account is always one. ``user`` signs in and uses the instance, nothing more.
    """

    ADMIN = "admin"
    USER = "user"


@dataclass(frozen=True, slots=True)  # conventions: allow-positional -- one-field value object
class Username:
    """A login name, compared case-insensitively: ``Admin`` and ``admin`` are the same account."""

    value: str
    """The name, NFKC-normalized and case-folded."""

    def __post_init__(self) -> None:
        """Normalize the name.

        Raises:
            InvalidUsernameError: The name is empty, too long or holds spaces or control
                characters.
        """
        # Frozen dataclass: normalise through object.__setattr__ so every instance is canonical.
        nfkc = unicodedata.normalize
        normalized = nfkc("NFKC", nfkc("NFKC", self.value).strip().casefold())  # Unicode D145
        invalid = (
            not normalized
            or len(normalized) > MAX_USERNAME_LENGTH
            or any(c.isspace() or unicodedata.category(c).startswith("C") for c in normalized)
        )
        if invalid:
            raise InvalidUsernameError(MAX_USERNAME_LENGTH)
        object.__setattr__(self, "value", normalized)

    def __str__(self) -> str:
        """Return the normalized name.

        Returns:
            ``value``.
        """
        return self.value


@dataclass(frozen=True, slots=True, kw_only=True)
class Account:
    """An account. ``password_hash`` is an encoded KDF hash, never the password.

    An account created by an external sign-in has no password (``password_hash`` is ``None``):
    it signs in through its identity provider only.
    """

    id: AccountId
    """Stable identifier of the account."""
    username: Username
    """The login name."""
    password_hash: str | None = field(repr=False)
    """Encoded KDF hash of the password; ``None`` for an account of an identity provider."""
    role: Role
    """What the account may do."""
    created_at: datetime
    """When the account was created."""
    disabled_at: datetime | None = None
    """When an operator disabled the account; ``None`` while it may sign in."""
    last_active_at: datetime | None = None
    """The hour (UTC, see ``activity_hour``) of the account's latest sign-in or authenticated
    request; ``None`` while it was never active (or not since activity was recorded)."""

    @property
    def is_disabled(self) -> bool:
        """Whether the account is locked out: no sign-in, no session, no token works for it.

        Returns:
            ``True`` once an operator disabled it, until one enables it again.
        """
        return self.disabled_at is not None

    @property
    def is_external(self) -> bool:
        """Whether the account signs in through an identity provider, never with a password.

        Returns:
            ``True`` when it has no password hash.
        """
        return self.password_hash is None

    def activity_due(self, now: datetime) -> bool:
        """Whether activity at ``now`` moves the recorded hour forward (once per hour at most).

        Args:
            now: When the account was active.

        Returns:
            ``True`` when ``now`` falls in a later hour than the recorded one, or none is.
        """
        return self.last_active_at is None or self.last_active_at < activity_hour(now)

    @property
    def is_operator(self) -> bool:
        """Whether the account manages the instance's local accounts.

        Returns:
            ``True`` for an ``admin``.
        """
        return self.role is Role.ADMIN


def activity_hour(moment: datetime) -> datetime:
    """Return the hour an account's activity is recorded as: kept to the hour, for privacy.

    Args:
        moment: A timezone-aware time.

    Returns:
        The start of its hour, in UTC.
    """
    return moment.astimezone(UTC).replace(minute=0, second=0, microsecond=0)


def hash_token(token: str) -> str:
    """Return the storage form of a session token.

    Tokens are 256 random bits, so a plain SHA-256 is enough (no salt or stretching, unlike a
    password): a leaked database cannot be turned back into usable tokens.

    Args:
        token: The secret token.

    Returns:
        Its SHA-256, in hex.
    """
    return hashlib.sha256(token.encode()).hexdigest()


@dataclass(frozen=True, slots=True, kw_only=True)
class Session:
    """A signed-in browser. Identified by the hash of its secret token, never by the token."""

    token_hash: str = field(repr=False)
    """SHA-256 of the session token (see ``hash_token``)."""
    account_id: AccountId
    """The signed-in account."""
    created_at: datetime
    """When the account signed in."""
    last_used_at: datetime
    """When the session last authenticated a request."""

    def expires_at(self) -> datetime:
        """When the session ends if it is not used again: idle or absolute timeout, first wins.

        Returns:
            The earlier of the idle and the absolute deadline.
        """
        return min(self.last_used_at + IDLE_TIMEOUT, self.created_at + ABSOLUTE_TIMEOUT)

    def is_expired(self, now: datetime) -> bool:
        """Whether the session is over at ``now``.

        Args:
            now: The current time.

        Returns:
            ``True`` once ``expires_at()`` has passed.
        """
        return now >= self.expires_at()


@dataclass(frozen=True, slots=True, kw_only=True)
class ApiToken:
    """A revocable credential for agents, the CLI and scripts. It acts as its account.

    Only the hash of the secret is kept; ``prefix`` (the first characters) lets a person tell
    tokens apart in a list. ``expires_at`` is ``None`` for a token that never expires.
    """

    id: str
    """Stable identifier of the token."""
    account_id: AccountId
    """The account the token acts as."""
    name: str
    """What the owner called the token, to tell it apart."""
    token_hash: str = field(repr=False)
    """SHA-256 of the secret (see ``hash_token``)."""
    prefix: str
    """The first characters of the secret, shown in lists."""
    created_at: datetime
    """When the token was created."""
    expires_at: datetime | None = None
    """When the token stops working; ``None`` for never."""
    last_used_at: datetime | None = None
    """When the token last authenticated a request; ``None`` if never used."""

    library_ids: frozenset[str] | None = None
    """Optional library selection; ``None`` allows every library the account can access."""

    def __post_init__(self) -> None:
        """Check the name.

        Raises:
            InvalidTokenNameError: The name is blank or too long.
        """
        if self.library_ids is not None:
            object.__setattr__(
                self, "library_ids", frozenset(v.casefold() for v in self.library_ids)
            )
        if not self.name.strip() or len(self.name) > MAX_TOKEN_NAME_LENGTH:
            raise InvalidTokenNameError(MAX_TOKEN_NAME_LENGTH)

    def is_expired(self, now: datetime) -> bool:
        """Whether the token no longer works at ``now``.

        Args:
            now: The current time.

        Returns:
            ``True`` when the token has an expiry and it has passed.
        """
        return self.expires_at is not None and now >= self.expires_at
