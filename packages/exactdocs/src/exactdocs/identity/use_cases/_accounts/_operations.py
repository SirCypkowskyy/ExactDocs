"""The account ports, built together so ``IdentityModule.build`` names one module for them."""

from dataclasses import dataclass
from typing import Self

from exactdocs.identity.ports.driven import (
    AccountRepository,
    ExternalIdentityRepository,
    FailedSignInLog,
    PasswordHasher,
    PreferencesRepository,
    SessionRepository,
    TokenRepository,
)
from exactdocs.identity.ports.driving import (
    Authenticate,
    ChangePassword,
    CreateToken,
    CreateUser,
    FindLeaderboardPeople,
    GetPreferences,
    ListAllTokens,
    ListTokens,
    ListUsers,
    LoginForToken,
    ResetPassword,
    RevokeToken,
    SavePreferences,
    SetUserDisabled,
)
from exactdocs.identity.use_cases._accounts._passwords import (
    ChangePasswordUseCase,
    ResetPasswordUseCase,
)
from exactdocs.identity.use_cases._accounts._preferences import (
    FindLeaderboardPeopleUseCase,
    GetPreferencesUseCase,
    SavePreferencesUseCase,
)
from exactdocs.identity.use_cases._accounts._tokens import (
    CreateTokenUseCase,
    ListAllTokensUseCase,
    ListTokensUseCase,
    LoginForTokenUseCase,
    RevokeTokenUseCase,
)
from exactdocs.identity.use_cases._accounts._users import (
    CreateUserUseCase,
    ListUsersUseCase,
    SetUserDisabledUseCase,
)
from exactdocs.identity.use_cases._role_rules._in_force import RoleRules
from exactdocs_kernel import Clock


@dataclass(frozen=True, slots=True, kw_only=True)
class AccountOperations:
    """Users, passwords, API tokens and preferences."""

    reset_password: ResetPassword
    """Set a new password for an account (operators only)."""
    change_password: ChangePassword
    """A signed-in person changes their own password (the current one checked, throttled)."""
    list_users: ListUsers
    """List every local account (operators only)."""
    create_user: CreateUser
    """Create a further local account (operators only; there is no self-signup)."""
    set_user_disabled: SetUserDisabled
    """Disable or enable an account (operators only)."""
    create_token: CreateToken
    """Create an API token for the caller."""
    login_for_token: LoginForToken
    """Exchange credentials for an API token (the CLI's login)."""
    list_tokens: ListTokens
    """List the caller's API tokens."""
    list_all_tokens: ListAllTokens
    """List every account's API tokens with their owners (operators)."""
    revoke_token: RevokeToken
    """Revoke one of the caller's API tokens."""
    get_preferences: GetPreferences
    """Return an account's interface preferences, or the defaults when it saved none."""
    save_preferences: SavePreferences
    """Save an account's interface preferences."""
    find_leaderboard_people: FindLeaderboardPeople
    """Tell which accounts may be shown by name on the people leaderboard (they opted in)."""

    @classmethod
    def build(
        cls,
        *,
        repository: AccountRepository,
        sessions: SessionRepository,
        tokens: TokenRepository,
        hasher: PasswordHasher,
        failures: FailedSignInLog,
        externals: ExternalIdentityRepository,
        preferences: PreferencesRepository,
        clock: Clock,
        authenticate: Authenticate,
        rules: RoleRules,
    ) -> Self:
        """Build the account ports around the given driven adapters.

        Args:
            repository: Where accounts are stored.
            sessions: Where browser sessions are stored.
            tokens: Where API tokens are stored.
            hasher: The password hasher.
            failures: The log of failed sign-ins, for the throttle.
            externals: The links of external identities to accounts.
            preferences: Where each account's interface preferences are saved.
            clock: The current time.
            authenticate: Checks a username and password, under the sign-in throttle.
            rules: The role rules in force.

        Returns:
            The ports, wired.
        """
        create_token = CreateTokenUseCase(tokens=tokens, clock=clock)
        return cls(
            reset_password=ResetPasswordUseCase(
                accounts=repository,
                sessions=sessions,
                tokens=tokens,
                hasher=hasher,
                failures=failures,
            ),
            change_password=ChangePasswordUseCase(
                accounts=repository,
                sessions=sessions,
                hasher=hasher,
                authenticate=authenticate,
                failures=failures,
                clock=clock,
            ),
            list_users=ListUsersUseCase(
                accounts=repository, externals=externals, tokens=tokens, clock=clock, rules=rules
            ),
            create_user=CreateUserUseCase(
                accounts=repository, hasher=hasher, failures=failures, clock=clock
            ),
            set_user_disabled=SetUserDisabledUseCase(
                accounts=repository,
                sessions=sessions,
                tokens=tokens,
                externals=externals,
                clock=clock,
            ),
            create_token=create_token,
            login_for_token=LoginForTokenUseCase(
                authenticate=authenticate, create_token=create_token
            ),
            list_tokens=ListTokensUseCase(tokens=tokens),
            list_all_tokens=ListAllTokensUseCase(tokens=tokens, accounts=repository, clock=clock),
            revoke_token=RevokeTokenUseCase(tokens=tokens),
            get_preferences=GetPreferencesUseCase(preferences=preferences),
            save_preferences=SavePreferencesUseCase(preferences=preferences),
            find_leaderboard_people=FindLeaderboardPeopleUseCase(
                preferences=preferences, accounts=repository
            ),
        )
