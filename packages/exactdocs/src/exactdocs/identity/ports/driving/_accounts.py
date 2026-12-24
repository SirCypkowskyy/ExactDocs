"""Users, passwords, API tokens and interface preferences."""

from typing import Protocol

from exactdocs.identity.dtos import (
    AccountPreferences,
    AccountSummary,
    AllTokensList,
    AllTokensQuery,
    ChangePasswordCommand,
    CreateTokenCommand,
    CreateUserCommand,
    GetPreferencesQuery,
    LeaderboardPeople,
    LeaderboardPeopleQuery,
    PasswordReset,
    ResetPasswordCommand,
    SavePreferencesCommand,
    SetUserDisabledCommand,
    TokenGrant,
    TokenList,
    TokenListQuery,
    UserList,
    UserListQuery,
    UserSummary,
)


class ListUsers(Protocol):
    """Every local account, for an operator."""

    async def __call__(self, query: UserListQuery) -> UserList:
        """Run the use case.

        Args:
            query: The filters, the sort and the page.

        Returns:
            A page of the accounts, oldest first unless sorted otherwise.
        """
        ...


class CreateUser(Protocol):
    """Create a further local account (operators only; there is no self-signup).

    Raises ``NotSetUpError`` before the first admin exists, ``UsernameTakenError`` for a taken
    name and ``ReservedUsernameError`` for a name the sign-in throttle needs for itself.
    """

    async def __call__(self, command: CreateUserCommand) -> UserSummary:
        """Run the use case.

        Args:
            command: The new account's username, password and role.

        Returns:
            The new account.
        """
        ...


class SetUserDisabled(Protocol):
    """Disable an account, ending its sessions and revoking its tokens, or enable it again.

    Raises ``UnknownAccountError`` when there is no such account, and ``LastOperatorError``
    rather than disable the last enabled admin.
    """

    async def __call__(self, command: SetUserDisabledCommand) -> UserSummary:
        """Run the use case.

        Args:
            command: The account, and whether to disable or enable it.

        Returns:
            The account as it is now.
        """
        ...


class ResetPassword(Protocol):
    """Set a new password and end every session of the account; ``UnknownAccountError`` if none."""

    async def __call__(self, command: ResetPasswordCommand) -> PasswordReset:
        """Run the use case.

        Args:
            command: The username and the new password.

        Returns:
            The account, and whether its username's sign-in throttle count and remembered
            sign-ins were cleared.
        """
        ...


class ChangePassword(Protocol):
    """A signed-in person changes their own password, proving the current one first.

    The current password is checked under the sign-in throttle: a wrong one is refused with
    ``WrongPasswordError`` and counted like a failed sign-in, and too many of them are refused with
    ``SignInThrottledError`` without being checked. An account without a password (it signs in
    through an identity provider) is refused with ``ExternalAccountError``.
    """

    async def __call__(
        self,
        account: AccountSummary,
        command: ChangePasswordCommand,
        *,
        session_token: str | None = None,
        client: str | None = None,
    ) -> None:
        """Run the use case: every other session of the account ends, ``session_token``'s stays.

        Args:
            account: The signed-in account.
            command: The current password and the new one.
            session_token: The session the change is made from, which stays signed in.
            client: The caller's address, for the sign-in throttle.
        """
        ...


class CreateToken(Protocol):
    """Mint an API token for an account; the secret is in the result and nowhere else."""

    async def __call__(self, account: AccountSummary, command: CreateTokenCommand) -> TokenGrant:
        """Run the use case; ``InvalidTokenExpiryError`` if ``expires_at`` is not in the future.

        Args:
            account: The account the token acts as.
            command: The token's name and expiry.

        Returns:
            The new token, with its secret.
        """
        ...


class ListTokens(Protocol):
    """The account's tokens, never their secrets."""

    async def __call__(self, account: AccountSummary, query: TokenListQuery) -> TokenList:
        """Run the use case.

        Args:
            account: The account whose tokens to list.
            query: The filters, the sort and the page.

        Returns:
            A page of the tokens, newest first unless sorted otherwise.
        """
        ...


class ListAllTokens(Protocol):
    """Every account's tokens with their owners, never their secrets, for an operator."""

    async def __call__(self, query: AllTokensQuery) -> AllTokensList:
        """Run the use case.

        Args:
            query: The filters, the sort and the page.

        Returns:
            A page of the tokens, newest first unless sorted otherwise.
        """
        ...


class RevokeToken(Protocol):
    """Delete one of the account's tokens; ``UnknownTokenError`` when it has none by this id."""

    async def __call__(self, account: AccountSummary, token_id: str) -> None:
        """Run the use case.

        Args:
            account: The account that owns the token.
            token_id: The token's id.
        """
        ...


class GetPreferences(Protocol):
    """An account's interface preferences, or the defaults when it never saved any."""

    async def __call__(self, query: GetPreferencesQuery) -> AccountPreferences:
        """Run the use case.

        Args:
            query: The account.

        Returns:
            Its preferences, and whether it saved them.
        """
        ...


class SavePreferences(Protocol):
    """Save an account's interface preferences, replacing the ones it had."""

    async def __call__(self, command: SavePreferencesCommand) -> AccountPreferences:
        """Run the use case.

        Args:
            command: The account and its new preferences, every setting given.

        Returns:
            The preferences as saved.
        """
        ...


class FindLeaderboardPeople(Protocol):
    """Tell which accounts may be shown by name on the people leaderboard (#510).

    Only accounts that exist, are enabled and opted in (``leaderboard_opt_in``); whether the
    operator turned the board on is not identity's to know.
    """

    async def __call__(self, query: LeaderboardPeopleQuery) -> LeaderboardPeople:
        """Run the use case.

        Args:
            query: The accounts asked about.

        Returns:
            Those that may be shown, with their usernames.
        """
        ...
