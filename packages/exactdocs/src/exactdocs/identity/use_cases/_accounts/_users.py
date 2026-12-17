"""Local accounts an operator lists, creates, disables and enables."""

from dataclasses import dataclass, replace
from uuid import uuid7

from exactdocs.identity.constants import LOCAL_SIGN_IN, RESERVED_IN_USERNAME, USER_SORT_FIELDS
from exactdocs.identity.dtos import (
    CreateUserCommand,
    SetUserDisabledCommand,
    UserList,
    UserListQuery,
    UserSummary,
)
from exactdocs.identity.errors import (
    LastOperatorError,
    NotSetUpError,
    ReservedUsernameError,
    UsernameTakenError,
)
from exactdocs.identity.models import Account, AccountId, Memberships, Username, rule_matches
from exactdocs.identity.ports.driven import (
    AccountRepository,
    ExternalIdentityRepository,
    FailedSignInLog,
    PasswordHasher,
    SessionRepository,
    TokenRepository,
)
from exactdocs.identity.use_cases._accounts._lookup import _find_account
from exactdocs.identity.use_cases._listing import _contains, _sortable
from exactdocs.identity.use_cases._role_rules._in_force import RoleRules
from exactdocs.identity.use_cases._sign_in._throttle import _clear_throttle
from exactdocs_kernel import Clock, parse_sort, sorted_page


@dataclass(frozen=True, slots=True, kw_only=True)
class ListUsersUseCase:
    """Implements ``ports.driving.ListUsers``.

    Three reads whatever the page: the accounts, the links (provider and groups) and the live
    token count of every account (one grouped query, not one per account).
    """

    accounts: AccountRepository
    """Where accounts are stored."""
    externals: ExternalIdentityRepository
    """The links of external accounts, for their provider and groups."""
    tokens: TokenRepository
    """Where API tokens are stored, for each account's count."""
    clock: Clock
    """The current time: expired tokens are not counted."""
    rules: RoleRules | None = None
    """The role rules in force, to say which match each account."""

    async def __call__(self, query: UserListQuery) -> UserList:
        """List a page of the accounts, disabled ones included, with where each signs in.

        Args:
            query: The filters, the sort and the page.

        Returns:
            The page, its next cursor and how many accounts match.
        """
        sort = parse_sort(query.sort, allowed=USER_SORT_FIELDS, default="created_at")
        links = await self.externals.groups_by_account()
        counts = await self.tokens.count_by_account(self.clock.now())
        matched, local = await self._matched_rules()
        users = []
        for account in await self.accounts.list_all():
            provider, groups = links.get(account.id, (None, []))
            users.append(
                UserSummary.from_model(
                    account,
                    provider=provider,
                    groups=groups,
                    token_count=counts.get(account.id, 0),
                    # A disabled account holds nothing, so no rule gives it a role.
                    rules=[] if account.is_disabled else matched.get(account.id, local),
                )
            )
        users = [
            u
            for u in users
            if _contains(u.username, query.q)
            and (query.role is None or u.role in query.role)
            and (query.disabled is None or u.disabled is query.disabled)
            and (query.provider is None or (u.provider or LOCAL_SIGN_IN) in query.provider)
        ]
        page = sorted_page(
            users,
            sort=sort,
            key_field="id",
            values={
                "created_at": lambda u: _sortable(u.created_at),
                "username": lambda u: u.username,
                "role": lambda u: u.role,
                "last_active_at": lambda u: _sortable(u.last_active_at),
                "token_count": lambda u: u.token_count,
            },
            key=lambda u: u.id,
            limit=query.limit,
            cursor=query.cursor,
            offset=query.offset,
        )
        return UserList.from_page(page)

    async def _matched_rules(self) -> tuple[dict[AccountId, list[str]], list[str]]:
        """Return the IDs of the role rules that match each account, in the order of the rules.

        Returns:
            The IDs by account created through a provider, and those of a local account (the
            default role's, if set).
        """
        if self.rules is None:
            return {}, []
        rules, policies = await self.rules.in_force(), self.rules.policies
        return {
            account: [rule.id for rule in rules if rule_matches(rule, found, policies)]
            for account, found in (await self.externals.memberships_by_account()).items()
        }, [rule.id for rule in rules if rule_matches(rule, Memberships(provider=None), policies)]


@dataclass(frozen=True, slots=True, kw_only=True)
class CreateUserUseCase:
    """Implements ``ports.driving.CreateUser``."""

    accounts: AccountRepository
    """Where accounts are stored."""
    hasher: PasswordHasher
    """The password hasher."""
    failures: FailedSignInLog
    """The sign-in throttle; any count the new username collected is dropped."""
    clock: Clock
    """The current time."""

    async def __call__(self, command: CreateUserCommand) -> UserSummary:
        """Create a further local account.

        Only after the setup: the first account must be the admin the setup makes. Once the
        account is stored, the throttle forgets whatever failures were counted against its
        username before it existed, so guesses at a name cannot lock its new owner out.

        Args:
            command: The new account's username, password and role.

        Returns:
            The new account.

        Raises:
            NotSetUpError: No account exists yet.
            ReservedUsernameError: The username holds ``RESERVED_IN_USERNAME``.
            UsernameTakenError: Another account has the username.
        """
        if not await self.accounts.any_exists():
            raise NotSetUpError
        username = Username(command.username)
        if RESERVED_IN_USERNAME in username.value:
            raise ReservedUsernameError(RESERVED_IN_USERNAME)
        if await self.accounts.get(username) is not None:
            raise UsernameTakenError  # cheap early exit; `add` below is the atomic check
        account = Account(
            id=AccountId(uuid7().hex),
            username=username,
            password_hash=await self.hasher.hash(command.password.get_secret_value()),
            role=command.role,
            created_at=self.clock.now(),
        )
        if not await self.accounts.add(account):
            raise UsernameTakenError
        await _clear_throttle(self.failures, username.value)
        return UserSummary.from_model(account)


@dataclass(frozen=True, slots=True, kw_only=True)
class SetUserDisabledUseCase:
    """Implements ``ports.driving.SetUserDisabled``."""

    accounts: AccountRepository
    """Where accounts are stored."""
    sessions: SessionRepository
    """Where browser sessions are stored."""
    tokens: TokenRepository
    """Where API tokens are stored."""
    externals: ExternalIdentityRepository
    """The links of external accounts: disabling drops their sealed provider tokens."""
    clock: Clock
    """The current time."""

    async def __call__(self, command: SetUserDisabledCommand) -> UserSummary:
        """Disable or enable the account. Doing what is already done is not an error.

        Disabling marks the account first, so a sign-in, a session or a token checked from
        then on is refused; then every session of the account ends and every token is
        revoked, so nothing issued before survives an enable either. Enabling first ends any
        session or token stored while the account was disabled (one that raced the disable),
        then lets the account sign in again, with its password unchanged. An unknown account is
        refused with ``UnknownAccountError``. Disabling an external account also drops its
        sealed provider tokens: nothing checks its memberships any more, and it stays disabled
        whatever its provider says.

        Args:
            command: The account (its username or id), and whether to disable or enable it.

        Returns:
            The account as it is now.

        Raises:
            LastOperatorError: The account is the last enabled admin.
        """
        account = await _find_account(
            self.accounts, account_id=command.id, username=command.username
        )
        if command.disabled == account.is_disabled:
            return UserSummary.from_model(account)
        disabled_at = self.clock.now() if command.disabled else None
        if not command.disabled:
            # Nothing can be issued legitimately while the account is disabled; a session or
            # token stored then raced the disable and must not come back to life now.
            await self._end_sessions_and_tokens(account.id)
        if not await self.accounts.set_disabled_at(account.id, disabled_at):
            raise LastOperatorError
        if command.disabled:
            await self._end_sessions_and_tokens(account.id)
            await self.externals.forget_tokens(account.id)
        return UserSummary.from_model(replace(account, disabled_at=disabled_at))

    async def _end_sessions_and_tokens(self, account_id: AccountId) -> None:
        """End every session of the account and revoke every token it holds.

        Args:
            account_id: The account.
        """
        await self.sessions.delete_for_account(account_id)
        await self.tokens.delete_for_account(account_id)
