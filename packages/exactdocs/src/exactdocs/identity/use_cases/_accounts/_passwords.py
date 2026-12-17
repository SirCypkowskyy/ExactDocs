"""Passwords: an operator resets one, a signed-in person changes their own."""

from dataclasses import dataclass
from datetime import datetime

from exactdocs.identity.dtos import (
    AccountSummary,
    AuthenticateQuery,
    ChangePasswordCommand,
    PasswordReset,
    ResetPasswordCommand,
)
from exactdocs.identity.errors import (
    ExternalAccountError,
    InvalidCredentialsError,
    NotSignedInError,
    WrongPasswordError,
)
from exactdocs.identity.models import AccountId, address_key, hash_token, known_sign_in_key
from exactdocs.identity.ports.driven import (
    AccountRepository,
    FailedSignInLog,
    PasswordHasher,
    SessionRepository,
    TokenRepository,
)
from exactdocs.identity.ports.driving import Authenticate
from exactdocs.identity.use_cases._accounts._lookup import _find_account
from exactdocs.identity.use_cases._sign_in._throttle import _clear_throttle, _forget_throttle
from exactdocs_kernel import Clock


@dataclass(frozen=True, slots=True, kw_only=True)
class ResetPasswordUseCase:
    """Implements ``ports.driving.ResetPassword``."""

    accounts: AccountRepository
    """Where accounts are stored."""
    sessions: SessionRepository
    """Where browser sessions are stored."""
    tokens: TokenRepository
    """Where API tokens are stored."""
    hasher: PasswordHasher
    """The password hasher."""
    failures: FailedSignInLog
    """The sign-in throttle; the account's username count and the addresses it remembers for the
    username are dropped once the password is set."""

    async def __call__(self, command: ResetPasswordCommand) -> PasswordReset:
        """Set the new password, then end all the account's sessions and revoke its API tokens.

        A reset is the recovery after a compromise, so nothing issued before it may survive.

        In this order, so nobody can sign in with the old password once the sessions are gone.
        Last, the username's throttle count is dropped, so the owner can sign in with the new
        password straight away, and so is every address remembered for the username (an address
        that signed in with the old password would otherwise go on skipping the username's
        count). The CLI has no client address, so none of them is kept. The client addresses'
        counts and other usernames' counts and remembered sign-ins stay. This only reaches other
        processes when the log is shared (the database-backed log, on PostgreSQL); an in-memory
        log belongs to the process that runs the reset.

        By then the reset itself is done, so a throttle that is busy or fails does not undo or
        fail it: the result says so (``throttle``, the worse of the two steps), and running the
        reset again is safe. An unknown account is refused with ``UnknownAccountError``.

        Args:
            command: The account (its username or id) and its new password.

        Returns:
            The account, and what became of its username's throttle count and remembered
            sign-ins.

        Raises:
            ExternalAccountError: The account signs in through an identity provider.
        """
        account = await _find_account(
            self.accounts, account_id=command.id, username=command.username
        )
        if account.is_external:
            raise ExternalAccountError  # it signs in through its provider: no password to set
        password_hash = await self.hasher.hash(command.password.get_secret_value())
        await self.accounts.set_password_hash(account.id, password_hash)
        await self.sessions.delete_for_account(account.id)
        await self.tokens.delete_for_account(account.id)
        throttle = await _clear_throttle(self.failures, str(account.username))
        return PasswordReset(account=AccountSummary.from_model(account), throttle=throttle)


@dataclass(frozen=True, slots=True, kw_only=True)
class ChangePasswordUseCase:
    """Implements ``ports.driving.ChangePassword``.

    The current password is checked by ``Authenticate``, so a wrong one costs what a failed
    sign-in costs (the same counts, per client address and per username) and too many of them are
    refused unchecked. Once the new password is stored, every other session of the account ends;
    the one the change was made from stays. API tokens are not touched: they never held the
    password, and the person revokes them on their own page if they may have leaked. Then, as a
    reset does (#322), the username's throttle count and every address remembered for it are
    dropped (those addresses signed in with the old password), and the address the change was
    made from, which knows the new one, is remembered again.
    """

    accounts: AccountRepository
    """Where accounts are stored."""
    sessions: SessionRepository
    """Where browser sessions are stored."""
    hasher: PasswordHasher
    """The password hasher."""
    authenticate: Authenticate
    """Checks the current password, under the sign-in throttle."""
    failures: FailedSignInLog
    """The sign-in throttle; the username's count and remembered addresses are dropped."""
    clock: Clock
    """The current time."""

    async def __call__(
        self,
        account: AccountSummary,
        command: ChangePasswordCommand,
        *,
        session_token: str | None = None,
        client: str | None = None,
    ) -> None:
        """Check the current password, store the new one and end the account's other sessions.

        Args:
            account: The signed-in account.
            command: The current password and the new one.
            session_token: The session the change is made from, which stays signed in.
            client: The caller's address, for the sign-in throttle.

        Raises:
            NotSignedInError: The account no longer exists.
            ExternalAccountError: The account has no password (it signs in through a provider).
            WrongPasswordError: The current password is wrong.
        """
        stored = await self.accounts.get_by_id(AccountId(account.id))
        if stored is None:
            raise NotSignedInError
        if stored.is_external:
            raise ExternalAccountError
        query = AuthenticateQuery(username=stored.username.value, password=command.current_password)
        try:
            await self.authenticate(query, client=client)
        except InvalidCredentialsError:
            raise WrongPasswordError from None
        password_hash = await self.hasher.hash(command.new_password.get_secret_value())
        await self.accounts.set_password_hash(stored.id, password_hash)
        await self.sessions.delete_others(
            stored.id, keep=hash_token(session_token) if session_token else None
        )
        username = stored.username.value
        await _clear_throttle(self.failures, username)
        if client:
            known = known_sign_in_key(stored.username, address_key(client))
            await _forget_throttle(
                lambda: _remember(self.failures, known, self.clock.now()),
                "the address the password was changed from is not remembered",
            )


async def _remember(failures: FailedSignInLog, key: str, now: datetime) -> bool:
    """Remember a successful sign-in, in the shape ``_forget_throttle`` reports on.

    Args:
        failures: The sign-in throttle.
        key: The sign-in key (a username at an address).
        now: When it succeeded.

    Returns:
        ``True``: remembering has no busy outcome.
    """
    await failures.remember_sign_in(key, now)
    return True
