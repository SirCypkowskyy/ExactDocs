"""API tokens: the caller's own, and every account's for operators."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response

from exactdocs.identity.adapters.driving.http._callers import CurrentCaller, build_operator
from exactdocs.identity.constants import ALL_TOKENS_ACTION, CREATE_TOKEN_DESCRIPTION
from exactdocs.identity.dtos import (
    AccountSummary,
    AllTokensList,
    AllTokensQuery,
    CreateTokenCommand,
    TokenGrant,
    TokenList,
    TokenListQuery,
)
from exactdocs.identity.ports.driving import CreateToken, ListAllTokens, ListTokens, RevokeToken


def build_tokens_router(
    *,
    create_token: CreateToken,
    list_tokens: ListTokens,
    revoke_token: RevokeToken,
    session_caller: CurrentCaller,
) -> APIRouter:
    """Expose ``/tokens``. Managing tokens takes a signed-in session, not a token.

    So a leaked token cannot mint itself a successor that outlives its own revocation.

    Args:
        create_token: The driving port that mints a token.
        list_tokens: The driving port that lists tokens.
        revoke_token: The driving port that revokes a token.
        session_caller: The dependency that requires a signed-in session.

    Returns:
        The router.
    """
    router = APIRouter(tags=["identity"], dependencies=[Depends(session_caller)])
    caller = Annotated[AccountSummary, Depends(session_caller)]

    @router.post("/tokens", status_code=201, description=CREATE_TOKEN_DESCRIPTION)
    async def create(
        command: CreateTokenCommand, account: caller, response: Response
    ) -> TokenGrant:
        """Create an API token for the signed-in account. The secret is in this response only.

        Args:
            command: The token's name and optional expiry.
            account: The signed-in account.
            response: The HTTP response, to forbid caching it.

        Returns:
            The new token, with its secret.
        """
        response.headers["Cache-Control"] = "no-store"  # the one time the secret is shown
        return await create_token(account, command)

    @router.get("/tokens")
    async def list_all(account: caller, query: Annotated[TokenListQuery, Query()]) -> TokenList:
        """List the signed-in account's API tokens, newest first, without their secrets.

        A page at a time; filter with `q`, order with `sort`; `total` counts every match.

        Args:
            account: The signed-in account.
            query: The filter, the sort, the page size and the cursor of the previous page.

        Returns:
            The page of tokens, its next cursor and the total.
        """
        return await list_tokens(account, query)

    @router.delete("/tokens/{token_id}", status_code=204)
    async def revoke(token_id: str, account: caller) -> None:
        """Revoke one of the signed-in account's API tokens; it stops working at once.

        Args:
            token_id: The token's id.
            account: The signed-in account.
        """
        await revoke_token(account, token_id)

    return router


def build_all_tokens_router(
    *, list_all_tokens: ListAllTokens, session_caller: CurrentCaller
) -> APIRouter:
    """Expose ``GET /users/tokens``: every account's API tokens, for an operator to tidy up.

    It needs a signed-in session of an ``admin`` (an API token is refused with 401, as for
    ``/users``); anyone else gets 403.

    Args:
        list_all_tokens: The driving port that lists every token.
        session_caller: The dependency that requires a signed-in session.

    Returns:
        The router.
    """
    operator = build_operator(caller=session_caller, action=ALL_TOKENS_ACTION)
    router = APIRouter(tags=["identity"], dependencies=[Depends(operator)])

    @router.get("/users/tokens", name="list_all_tokens")
    async def get_all_tokens(query: Annotated[AllTokensQuery, Query()]) -> AllTokensList:
        """List the API tokens of every account, newest first, never their secrets. Operators only.

        Each token comes with its owner (`owner_id`, `owner`), its prefix, its expiry and its
        last use, expired ones not yet removed included. Filter with `q` (the token's name),
        `owner_id`, `expired` and `unused`; order with `sort`; `total` counts every match. Needs
        a signed-in session; an API token is refused (401).

        Args:
            query: The filters, the sort, the page size and the cursor or offset.

        Returns:
            The page of tokens, its next cursor and the total.
        """
        return await list_all_tokens(query)

    return router
