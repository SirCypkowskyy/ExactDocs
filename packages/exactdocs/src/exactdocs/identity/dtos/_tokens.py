"""API tokens: creating, listing and granting them."""

from datetime import datetime
from typing import Annotated, Self

from pydantic import (
    AwareDatetime,
    Field,
    StringConstraints,
    WithJsonSchema,
)

from exactdocs.identity.constants import (
    ALL_TOKENS_SORT_FIELDS,
    MAX_TOKEN_NAME_INPUT,
    TOKEN_NAME_DESCRIPTION,
    TOKEN_SORT_FIELDS,
)
from exactdocs.identity.dtos._base import Dto, LibrarySelection, PageQuery
from exactdocs.identity.models import (
    ApiToken,
)
from exactdocs_kernel import (
    MAX_NAME,
    Page,
)

type TokenSort = Annotated[
    str,
    StringConstraints(max_length=MAX_NAME),
    WithJsonSchema(
        {
            "type": "string",
            "enum": [*TOKEN_SORT_FIELDS, *(f"-{name}" for name in TOKEN_SORT_FIELDS)],
            "maxLength": MAX_NAME,
        }
    ),
]
"""A sort of the caller's tokens as a request names it: a field of ``TOKEN_SORT_FIELDS``, with
``-`` before it for descending. The value stays the text that was sent, and the use case answers
an unknown field with a 422."""
type AllTokensSort = Annotated[
    str,
    StringConstraints(max_length=MAX_NAME),
    WithJsonSchema(
        {
            "type": "string",
            "enum": [*ALL_TOKENS_SORT_FIELDS, *(f"-{name}" for name in ALL_TOKENS_SORT_FIELDS)],
            "maxLength": MAX_NAME,
        }
    ),
]
"""A sort of every account's tokens as a request names it: a field of
``ALL_TOKENS_SORT_FIELDS``, with ``-`` before it for descending. The value stays the text that
was sent, and the use case answers an unknown field with a 422."""


class CreateTokenCommand(LibrarySelection):
    """A new API token for the caller. ``expires_at`` (timezone-aware) is optional."""

    name: str = Field(max_length=MAX_TOKEN_NAME_INPUT, description=TOKEN_NAME_DESCRIPTION)
    """Label of the new token; its schema description is ``TOKEN_NAME_DESCRIPTION``."""
    expires_at: AwareDatetime | None = None
    """When the token stops working (in the future, with a timezone); omit it for no expiry."""


class TokenSummary(LibrarySelection):
    """A token as listed: everything but the secret."""

    id: str
    """Stable identifier of the token, used to revoke it."""
    name: str
    """Label the token was given when it was created."""
    prefix: str
    """The first characters of the secret (`exd_` and four more), to recognise the token."""
    created_at: datetime
    """When the token was created."""
    expires_at: datetime | None
    """When the token stops working; `null` for a token that never expires."""
    last_used_at: datetime | None
    """When the token last authenticated a request; `null` if it was never used."""

    @classmethod
    def from_model(cls, token: ApiToken) -> Self:
        """Map a domain entity to its boundary representation.

        Args:
            token: The token.

        Returns:
            Its summary, without the secret.
        """
        return cls(
            id=token.id,
            name=token.name,
            prefix=token.prefix,
            created_at=token.created_at,
            expires_at=token.expires_at,
            last_used_at=token.last_used_at,
            library_ids=token.library_ids,
        )


class TokenListQuery(PageQuery):
    """How the caller's token list is filtered, sorted and paged."""

    sort: TokenSort | None = Field(
        default=None,
        description=(
            "The sort field; prefix `-` for descending. Default: `-created_at`. A token that "
            "never expires or was never used sorts first by its expiry or last use. An unknown "
            "field is a 422."
        ),
    )
    """The sort field; its schema lists ``TOKEN_SORT_FIELDS``."""


class TokenList(Dto):
    """A page of the caller's tokens, newest first unless sorted otherwise."""

    tokens: list[TokenSummary]
    """The tokens of this page."""
    next_cursor: str | None
    """Pass as `cursor` to get the next page; null on the last page."""
    total: int
    """How many of the caller's tokens match the filters, across every page."""

    @classmethod
    def from_page(cls, page: Page[TokenSummary]) -> Self:
        """Wrap a page of tokens.

        Args:
            page: The tokens and the cursor of the next page.

        Returns:
            The page at the boundary.
        """
        return cls(tokens=list(page.items), next_cursor=page.next_cursor, total=page.total or 0)


class AccountTokenSummary(TokenSummary):
    """A token as an operator sees it in the list of every token: with its owner, no secret."""

    owner_id: str
    """The id of the account that holds the token."""
    owner: str
    """The username of the account that holds the token."""

    @classmethod
    def of(cls, token: ApiToken, owner: str) -> Self:
        """Map a token and its owner's username to their boundary representation.

        Args:
            token: The token.
            owner: The username of its account.

        Returns:
            Its summary, with its owner, without the secret.
        """
        return cls(
            **TokenSummary.from_model(token).model_dump(), owner_id=token.account_id, owner=owner
        )


class AllTokensQuery(PageQuery):
    """How the list of every account's tokens is filtered, sorted and paged."""

    sort: AllTokensSort | None = Field(
        default=None,
        description=(
            "The sort field; prefix `-` for descending. Default: `-created_at`. A token that "
            "never expires or was never used sorts first by its expiry or last use; `owner` "
            "sorts by username. An unknown field is a 422."
        ),
    )
    """The sort field; its schema lists ``ALL_TOKENS_SORT_FIELDS``."""
    owner_id: str | None = Field(default=None, max_length=MAX_NAME)
    """Only the tokens of the account with this id."""
    expired: bool | None = None
    """`true`: only tokens whose expiry has passed (they no longer work); `false`: only the
    others."""
    unused: bool | None = None
    """`true`: only tokens that never authenticated a request; `false`: only used ones."""


class AllTokensList(Dto):
    """A page of every account's tokens, newest first unless sorted otherwise."""

    tokens: list[AccountTokenSummary]
    """The tokens of this page."""
    next_cursor: str | None
    """Pass as `cursor` to get the next page; null on the last page."""
    total: int
    """How many tokens match the filters, across every page."""

    @classmethod
    def from_page(cls, page: Page[AccountTokenSummary]) -> Self:
        """Wrap a page of tokens.

        Args:
            page: The tokens and the cursor of the next page.

        Returns:
            The page at the boundary.
        """
        return cls(tokens=list(page.items), next_cursor=page.next_cursor, total=page.total or 0)


class TokenGrant(TokenSummary):
    """A new token. ``token`` is the only copy of the secret and is never shown again."""

    token: str = Field(repr=False)
    """The token's secret, shown only this once: send it as `Authorization: Bearer <token>`."""
