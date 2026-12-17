"""Setup, password sign-in and sign-out of local accounts."""

import math
from dataclasses import dataclass
from datetime import timedelta
from uuid import uuid7

from exactdocs.identity.dtos import (
    AccountSummary,
    AuthenticateQuery,
    CreateFirstAdminCommand,
    SessionGrant,
    SetupState,
)
from exactdocs.identity.errors import (
    AlreadySetUpError,
    InvalidCredentialsError,
    InvalidUsernameError,
    SignInThrottledError,
)
from exactdocs.identity.models import (
    Account,
    AccountId,
    Role,
    Username,
    address_key,
    hash_token,
    known_sign_in_key,
)
from exactdocs.identity.ports.driven import (
    AccountRepository,
    FailedSignInLog,
    PasswordHasher,
    SessionRepository,
)
from exactdocs.identity.ports.driving import Authenticate
from exactdocs.identity.use_cases._sign_in._sessions import _record_activity, _start_session
from exactdocs_kernel import Clock


@dataclass(frozen=True, slots=True, kw_only=True)
class GetSetupStateUseCase:
    """Implements ``ports.driving.GetSetupState``."""

    repository: AccountRepository
    """Where accounts are stored."""

    async def __call__(self) -> SetupState:
        """Report that setup is required until the first account exists.

        Returns:
            Whether setup is still required.
        """
        return SetupState(setup_required=not await self.repository.any_exists())


@dataclass(frozen=True, slots=True, kw_only=True)
class CreateFirstAdminUseCase:
    """Implements ``ports.driving.CreateFirstAdmin``."""

    repository: AccountRepository
    """Where accounts are stored."""
    hasher: PasswordHasher
    """The password hasher."""
    clock: Clock
    """The current time."""

    async def __call__(self, command: CreateFirstAdminCommand) -> AccountSummary:
        """Create the admin, or raise ``AlreadySetUpError`` when an account exists.

        Args:
            command: The first admin's username and password.

        Returns:
            The new account.

        Raises:
            AlreadySetUpError: An account exists already.
        """
        if await self.repository.any_exists():
            raise AlreadySetUpError  # cheap early exit; `add_first` below is the atomic check
        username = Username(command.username)
        account = Account(
            id=AccountId(uuid7().hex),
            username=username,
            password_hash=await self.hasher.hash(command.password.get_secret_value()),
            role=Role.ADMIN,
            created_at=self.clock.now(),
        )
        if not await self.repository.add_first(account):
            raise AlreadySetUpError
        return AccountSummary.from_model(account)


@dataclass(frozen=True, slots=True, kw_only=True)
class AuthenticateUseCase:
    """Implements ``ports.driving.Authenticate``.

    The one place a password is checked, so every way to sign in shares the throttle: attempts
    are counted per client address and per username, and once either is past
    ``FREE_FAILURES`` the next attempt must wait (``SignInThrottledError``), doubling each time.
    Each attempt is counted before its password is checked, in the same atomic step as the
    check (``FailedSignInLog.charge``), so attempts made at the same time get no more guesses
    than attempts made one by one. A refused attempt is not counted and its password is not
    checked; a right password takes its own attempt back.

    An address that has signed into a username before (``REMEMBER_SIGN_INS_FOR``) is not held
    to that username's count, only to its own: others' failures for the username cannot lock
    its owner out of a machine they already use.
    """

    repository: AccountRepository
    """Where accounts are stored."""
    hasher: PasswordHasher
    """The password hasher."""
    failures: FailedSignInLog
    """The sign-in throttle's counts."""
    clock: Clock
    """The current time."""

    async def __call__(
        self, query: AuthenticateQuery, *, client: str | None = None
    ) -> AccountSummary:
        """Return the account when the password matches; the same error for every failure.

        Args:
            query: The username and password.
            client: The caller's address, when known.

        Returns:
            The account the credentials belong to.

        Raises:
            SignInThrottledError: Too many recent failures from the address or for the username.
            InvalidCredentialsError: The username is unknown or the password is wrong.
        """
        password = query.password.get_secret_value()
        try:
            username: Username | None = Username(query.username)
        except InvalidUsernameError:
            username = None
        address = address_key(client) if client else None
        known = known_sign_in_key(username, address) if username and address else None
        now = self.clock.now()
        trusted = known is not None and await self.failures.signed_in_before(known, now)
        keys = [
            *([address] if address else []),
            *([f"username:{username}"] if username and not trusted else []),
        ]
        wait = await self.failures.charge(keys, now)
        if wait > timedelta(0):
            raise SignInThrottledError(math.ceil(wait.total_seconds()))
        account = await self.repository.get(username) if username else None
        if account is None or account.password_hash is None:
            # Spend the same time as a real check, so response time does not reveal which
            # usernames exist, nor which sign in through an identity provider (no password).
            await self.hasher.hash(password)
            raise InvalidCredentialsError
        if not await self.hasher.verify(account.password_hash, password):
            raise InvalidCredentialsError
        if account.is_disabled:
            # Checked after the password, with the same error and the attempt still counted, so
            # the answer tells nobody whether the account exists, is disabled or the password
            # is wrong.
            raise InvalidCredentialsError
        # The account's own count starts over; the address only gets this attempt back (its
        # wait is not restarted), so one good password does not buy an address a fresh round of
        # guesses at others.
        # A busy throttle skips this (and logs it): the owner then waits out the count, as before.
        await self.failures.forget(f"username:{username}")
        if address and known:
            await self.failures.refund(address, now)
            await self.failures.remember_sign_in(known, self.clock.now())
        await _record_activity(self.repository, account, now)
        return AccountSummary.from_model(account)


@dataclass(frozen=True, slots=True, kw_only=True)
class SignInUseCase:
    """Implements ``ports.driving.SignIn``."""

    authenticate: Authenticate
    """Checks the credentials, under the sign-in throttle."""
    sessions: SessionRepository
    """Where browser sessions are stored."""
    clock: Clock
    """The current time."""

    async def __call__(
        self,
        query: AuthenticateQuery,
        previous_token: str | None = None,
        *,
        client: str | None = None,
    ) -> SessionGrant:
        """Start a session for the account the credentials belong to.

        The session the request arrived with (``previous_token``) is deleted, so signing in
        again does not leave a stale row behind. ``client`` is the caller's address, for the
        sign-in throttle.

        Args:
            query: The username and password.
            previous_token: The caller's current session token, if any.
            client: The caller's address, when known.

        Returns:
            The new session, with its secret token.
        """
        account = await self.authenticate(query, client=client)
        return await _start_session(self.sessions, self.clock, account, previous_token)


@dataclass(frozen=True, slots=True, kw_only=True)
class SignOutUseCase:
    """Implements ``ports.driving.SignOut``."""

    sessions: SessionRepository
    """Where browser sessions are stored."""

    async def __call__(self, token: str) -> None:
        """Delete the session on the server, so a copied cookie stops working too.

        Args:
            token: The session token.
        """
        await self.sessions.delete(hash_token(token))
