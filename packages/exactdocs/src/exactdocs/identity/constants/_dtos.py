"""Constants of the identity DTOs: request limits and the OpenAPI descriptions built from them."""

from typing import Final

from exactdocs.identity.constants._models import (
    MAX_TOKEN_NAME_LENGTH,
    MAX_USERNAME_LENGTH,
    RESERVED_IN_USERNAME,
)

MIN_PASSWORD_LENGTH: Final[int] = 12
"""Shortest password an account may have, in characters."""
MAX_PASSWORD_LENGTH: Final[int] = 1024
"""Bounds the work a request can make the hasher do."""
MAX_TOKEN_NAME_INPUT: Final[int] = 4 * MAX_TOKEN_NAME_LENGTH
"""Longest token name a request may send: a cap on the raw input, checked before it is trimmed and
held to ``MAX_TOKEN_NAME_LENGTH``.
"""
USERNAME_DESCRIPTION: Final[str] = (
    f"Login name of the first admin: 1 to {MAX_USERNAME_LENGTH} characters once normalised "
    "(Unicode NFKC, trimmed, case-folded), no whitespace or control characters."
)
"""OpenAPI description of the first admin's username, built from the limit so it cannot drift."""
NEW_USERNAME_DESCRIPTION: Final[str] = (
    f"Login name of the new account: 1 to {MAX_USERNAME_LENGTH} characters once normalised "
    "(Unicode NFKC, trimmed, case-folded), no whitespace or control characters, and not "
    f"`{RESERVED_IN_USERNAME}`. Taken names are refused with `username_taken` (409)."
)
"""OpenAPI description of a new local account's username, built from the limits."""
NEW_PASSWORD_DESCRIPTION: Final[str] = f"{MIN_PASSWORD_LENGTH} to {MAX_PASSWORD_LENGTH} characters."
"""OpenAPI description tail of a password being set, built from the limits so they cannot drift."""
TOKEN_NAME_DESCRIPTION: Final[str] = (
    f"Label of the new token, to tell it apart in the token list: 1 to {MAX_TOKEN_NAME_LENGTH} "
    f"characters once trimmed. `maxLength` ({MAX_TOKEN_NAME_INPUT}) only caps the raw input; "
    f"a name longer than {MAX_TOKEN_NAME_LENGTH} characters after trimming, or a blank one, is "
    "refused with `invalid_token_name` (422)."
)
"""OpenAPI description of a new token's name, built from the limits so they cannot drift."""
USER_SORT_FIELDS: Final[tuple[str, ...]] = (
    "created_at",
    "username",
    "role",
    "last_active_at",
    "token_count",
)
"""What the users list can be sorted by; `created_at` (oldest first) is the default."""
LOCAL_SIGN_IN: Final[str] = "password"
"""The users list's `provider` filter value of a local account (it signs in with a password); no
identity provider may take this name."""
TOKEN_SORT_FIELDS: Final[tuple[str, ...]] = ("created_at", "name", "expires_at", "last_used_at")
"""What the token list can be sorted by; `-created_at` (newest first) is the default."""
ALL_TOKENS_SORT_FIELDS: Final[tuple[str, ...]] = (*TOKEN_SORT_FIELDS, "owner")
"""What the list of every account's tokens can be sorted by; `-created_at` is the default."""
ALL_TOKENS_ACTION: Final[str] = "lists the API tokens of every account"
"""What only an instance operator does, for the 403 of the list of every token."""
GRANT_SORT_FIELDS: Final[tuple[str, ...]] = ("kind", "subject", "role")
"""What a library's grants can be sorted by; `kind` (users, then groups, by name) is the default."""
ACCESS_LOG_SORT_FIELDS: Final[tuple[str, ...]] = ("at", "library", "change")
"""What the access log can be sorted by; `-at` (newest first) is the default. Ties go by the
event's ID, in the same direction."""
ACCESS_LOG_DEFAULT_SORT: Final[str] = "-at"
"""The access log's order without a ``sort``: newest first."""
ACCESS_LOG_ACTION: Final[str] = "reads the access log of every library"
"""What only an instance operator does, for the 403 of the instance-wide access log."""
