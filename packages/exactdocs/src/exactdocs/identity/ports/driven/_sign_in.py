"""Browser sessions, the sign-in throttle's log and the check of Cloudflare Access tokens."""

from collections.abc import Sequence
from datetime import datetime, timedelta
from typing import Protocol

from exactdocs.identity.models import AccessClaims, AccountId, FailedSignIns, Session


class SessionRepository(Protocol):
    """Persistence for sessions, keyed by token hash."""

    async def add(self, session: Session) -> None:
        """Store a new session.

        Args:
            session: The session.
        """
        ...

    async def get(self, token_hash: str) -> Session | None:
        """Return the session with this token hash, or ``None``.

        Args:
            token_hash: The hash of the session token.

        Returns:
            The session, or ``None``.
        """
        ...

    async def touch(self, token_hash: str, at: datetime) -> None:
        """Record that the session was used at ``at``.

        Args:
            token_hash: The hash of the session token.
            at: When it was used.
        """
        ...

    async def delete(self, token_hash: str) -> None:
        """Remove the session (nothing happens when it does not exist).

        Args:
            token_hash: The hash of the session token.
        """
        ...

    async def delete_for_account(self, account_id: AccountId) -> None:
        """Remove every session of the account.

        Args:
            account_id: The account's id.
        """
        ...

    async def delete_others(self, account_id: AccountId, *, keep: str | None) -> None:
        """Remove every session of the account but the one with the token hash ``keep``.

        Args:
            account_id: The account's id.
            keep: The hash of the session token that stays; ``None`` removes them all.
        """
        ...

    async def delete_expired(self, *, idle_before: datetime, created_before: datetime) -> None:
        """Remove sessions last used before ``idle_before`` or created before ``created_before``.

        Args:
            idle_before: Idle deadline: sessions last used before it go.
            created_before: Absolute deadline: sessions created before it go.
        """
        ...


class FailedSignInLog(Protocol):
    """The sign-in throttle's state: attempt counts, and which address signed into which username.

    Counts are keyed by client address (``address:...``) or ``username:...``. The log may forget
    a record at any time (e.g. to stay within a memory bound): that only makes the throttle more
    lenient, never refuses anyone.
    """

    async def charge(self, keys: Sequence[str], now: datetime) -> timedelta:
        """Count one attempt against every key, unless one of them must still wait.

        The check and the count are one atomic step, so attempts made at the same time cannot
        all pass the check before any is counted. Returns the longest wait; when it is above zero
        nothing was counted.

        Args:
            keys: The throttle keys of the attempt (its address and its username).
            now: When the attempt is made.

        Returns:
            The longest wait among the keys; zero when the attempt was counted and may go ahead.
        """
        ...

    async def refund(self, key: str, charged_at: datetime) -> None:
        """Take back the attempt charged under ``key`` at ``charged_at`` (a right password).

        If no later attempt was charged since, the record goes back to how it was before that
        attempt, so the wait is not restarted; otherwise only the count goes down.

        Args:
            key: The throttle key.
            charged_at: The ``now`` the attempt was charged with.
        """
        ...

    async def get(self, key: str) -> FailedSignIns | None:
        """Return the record under ``key``, or ``None``.

        Args:
            key: The throttle key.

        Returns:
            The record, or ``None``.
        """
        ...

    async def forget(self, key: str) -> bool:
        """Drop the record under ``key`` (nothing happens when there is none).

        Args:
            key: The throttle key.

        Returns:
            ``True`` once no record is left under ``key`` (dropped, or there was none);
            ``False`` when the log was too busy to take the key's turn and skipped it.
        """
        ...

    async def forget_remembered(self, username: str) -> bool:
        """Forget every address remembered for ``username`` (``models.known_sign_ins_prefix``).

        Other usernames' remembered sign-ins and every count stay as they are.

        Args:
            username: The (normalised) username.

        Returns:
            ``True`` once none is left (dropped, or there was none); ``False`` when the log was
            too busy to take their turn and kept some of them (possibly all). Running it again
            is safe and forgets the rest.
        """
        ...

    async def remember_sign_in(self, key: str, now: datetime) -> None:
        """Note that the sign-in ``key`` (a username at an address) just succeeded.

        Args:
            key: The sign-in key.
            now: When the sign-in succeeded.
        """
        ...

    async def signed_in_before(self, key: str, now: datetime) -> bool:
        """Whether ``key`` succeeded within ``REMEMBER_SIGN_INS_FOR`` of ``now``.

        Args:
            key: The sign-in key.
            now: The current time.

        Returns:
            ``True`` when it did.
        """
        ...


class AccessAssertionVerifier(Protocol):
    """Checks the application token Cloudflare Access puts on each request it lets through.

    The adapter accepts a token only with a valid signature by a key of the team's certs, the
    configured issuer (the team domain) and one of the configured audiences, and valid times.
    It raises ``AccessAssertionRefusedError`` for a token that does not check out and
    ``ProviderUnavailableError`` when the team's certs cannot be fetched. It never logs or raises
    with a token.
    """

    async def verify(self, assertion: str) -> AccessClaims:
        """Validate an Access application token and return who it is about.

        Args:
            assertion: The compact JWT, from the ``Cf-Access-Jwt-Assertion`` header or the
                ``CF_Authorization`` cookie.

        Returns:
            The person or service token the token names.
        """
        ...
