"""API tokens: creating, listing and revoking them."""

import secrets
from dataclasses import dataclass
from uuid import uuid7

from exactdocs.identity.constants import (
    ALL_TOKENS_SORT_FIELDS,
    MAX_TOKENS_PER_ACCOUNT,
    PREFIX_SHOWN,
    TOKEN_BYTES,
    TOKEN_SORT_FIELDS,
    VALUE_PREFIX,
)
from exactdocs.identity.dtos import (
    AccountSummary,
    AccountTokenSummary,
    AllTokensList,
    AllTokensQuery,
    AuthenticateQuery,
    CreateTokenCommand,
    LoginForTokenCommand,
    TokenGrant,
    TokenList,
    TokenListQuery,
    TokenSummary,
)
from exactdocs.identity.errors import InvalidTokenExpiryError, TooManyTokensError, UnknownTokenError
from exactdocs.identity.models import AccountId, ApiToken, hash_token
from exactdocs.identity.ports.driven import AccountRepository, TokenRepository
from exactdocs.identity.ports.driving import Authenticate, CreateToken
from exactdocs.identity.use_cases._listing import _contains, _sortable
from exactdocs_kernel import Clock, parse_sort, sorted_page


@dataclass(frozen=True, slots=True, kw_only=True)
class CreateTokenUseCase:
    """Implements ``ports.driving.CreateToken``."""

    tokens: TokenRepository
    """Where API tokens are stored."""
    clock: Clock
    """The current time."""

    async def __call__(self, account: AccountSummary, command: CreateTokenCommand) -> TokenGrant:
        """Mint a token. Only its hash is stored; the secret is returned this once.

        Args:
            account: The account the token acts as.
            command: The token's name and expiry.

        Returns:
            The new token, with its secret.

        Raises:
            InvalidTokenExpiryError: ``expires_at`` is not in the future.
            TooManyTokensError: The account holds ``MAX_TOKENS_PER_ACCOUNT`` tokens already.
        """
        now = self.clock.now()
        if command.expires_at is not None and command.expires_at <= now:
            raise InvalidTokenExpiryError
        await self.tokens.delete_expired(now)
        if len(await self.tokens.list_for_account(AccountId(account.id))) >= MAX_TOKENS_PER_ACCOUNT:
            raise TooManyTokensError(MAX_TOKENS_PER_ACCOUNT)
        secret = VALUE_PREFIX + secrets.token_urlsafe(TOKEN_BYTES)
        token = ApiToken(
            id=uuid7().hex,
            account_id=AccountId(account.id),
            name=command.name.strip(),
            token_hash=hash_token(secret),
            prefix=secret[:PREFIX_SHOWN],
            created_at=now,
            expires_at=command.expires_at,
            library_ids=command.library_ids,
        )
        await self.tokens.add(token)
        return TokenGrant(**TokenSummary.from_model(token).model_dump(), token=secret)


@dataclass(frozen=True, slots=True, kw_only=True)
class LoginForTokenUseCase:
    """Implements ``ports.driving.LoginForToken``."""

    authenticate: Authenticate
    """Checks the credentials, under the sign-in throttle."""
    create_token: CreateToken
    """Mints the token."""

    async def __call__(
        self, command: LoginForTokenCommand, *, client: str | None = None
    ) -> TokenGrant:
        """Mint a token for the account the credentials belong to (``client``: see ``SignIn``).

        Args:
            command: The credentials and the new token's name and expiry.
            client: The caller's address, when known.

        Returns:
            The new token, with its secret.
        """
        query = AuthenticateQuery(username=command.username, password=command.password)
        account = await self.authenticate(query, client=client)
        return await self.create_token(
            account,
            CreateTokenCommand(
                name=command.name, expires_at=command.expires_at, library_ids=command.library_ids
            ),
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class ListTokensUseCase:
    """Implements ``ports.driving.ListTokens``."""

    tokens: TokenRepository
    """Where API tokens are stored."""

    async def __call__(self, account: AccountSummary, query: TokenListQuery) -> TokenList:
        """List a page of the account's tokens without their secrets.

        Args:
            account: The account whose tokens to list.
            query: The filters, the sort and the page.

        Returns:
            The page, its next cursor and how many tokens match.
        """
        sort = parse_sort(query.sort, allowed=TOKEN_SORT_FIELDS, default="-created_at")
        found = await self.tokens.list_for_account(AccountId(account.id))
        tokens = [TokenSummary.from_model(t) for t in found if _contains(t.name, query.q)]
        page = sorted_page(
            tokens,
            sort=sort,
            key_field="id",
            values={
                "created_at": lambda t: _sortable(t.created_at),
                "name": lambda t: t.name.casefold(),
                "expires_at": lambda t: _sortable(t.expires_at),
                "last_used_at": lambda t: _sortable(t.last_used_at),
            },
            key=lambda t: t.id,
            limit=query.limit,
            cursor=query.cursor,
            offset=query.offset,
        )
        return TokenList.from_page(page)


@dataclass(frozen=True, slots=True, kw_only=True)
class ListAllTokensUseCase:
    """Implements ``ports.driving.ListAllTokens``.

    Two reads whatever the page: every token and every account (for the owners' usernames).
    """

    tokens: TokenRepository
    """Where API tokens are stored."""
    accounts: AccountRepository
    """Where accounts are stored, for the owners' usernames."""
    clock: Clock
    """The current time, for the ``expired`` filter."""

    async def __call__(self, query: AllTokensQuery) -> AllTokensList:
        """List a page of every account's tokens with their owners, without their secrets.

        Args:
            query: The filters, the sort and the page.

        Returns:
            The page, its next cursor and how many tokens match.
        """
        sort = parse_sort(query.sort, allowed=ALL_TOKENS_SORT_FIELDS, default="-created_at")
        now = self.clock.now()
        owners = {a.id: a.username.value for a in await self.accounts.list_all()}
        tokens = [
            AccountTokenSummary.of(t, owners.get(t.account_id, ""))
            for t in await self.tokens.list_all()
            if _contains(t.name, query.q)
            and (query.owner_id is None or t.account_id == query.owner_id)
            and (query.expired is None or t.is_expired(now) is query.expired)
            and (query.unused is None or (t.last_used_at is None) is query.unused)
        ]
        page = sorted_page(
            tokens,
            sort=sort,
            key_field="id",
            values={
                "created_at": lambda t: _sortable(t.created_at),
                "name": lambda t: t.name.casefold(),
                "expires_at": lambda t: _sortable(t.expires_at),
                "last_used_at": lambda t: _sortable(t.last_used_at),
                "owner": lambda t: t.owner,
            },
            key=lambda t: t.id,
            limit=query.limit,
            cursor=query.cursor,
            offset=query.offset,
        )
        return AllTokensList.from_page(page)


@dataclass(frozen=True, slots=True, kw_only=True)
class RevokeTokenUseCase:
    """Implements ``ports.driving.RevokeToken``."""

    tokens: TokenRepository
    """Where API tokens are stored."""

    async def __call__(self, account: AccountSummary, token_id: str) -> None:
        """Delete the token, so it stops working at once.

        Args:
            account: The account that owns the token.
            token_id: The token's id.

        Raises:
            UnknownTokenError: The account has no token by this id.
        """
        if not await self.tokens.delete(AccountId(account.id), token_id):
            raise UnknownTokenError
