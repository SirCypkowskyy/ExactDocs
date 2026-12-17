"""Create, list and revoke API tokens."""

from typing import Annotated

from cyclopts import Parameter
from cyclopts.validators import Number

from exactdocs.bootstrap.cli import library as lib
from exactdocs.bootstrap.cli.commands.remote import client
from exactdocs.bootstrap.cli.commands.remote.auth import password_session
from exactdocs.bootstrap.cli.commands.remote.client import (
    JsonOption,
    PasswordStdin,
    UrlOption,
    UsernameOption,
)
from exactdocs.bootstrap.cli.constants import DEFAULT_TOKEN_DAYS


def token_create(
    name: str,
    *,
    expires_in: Annotated[
        int, Parameter(help="Days until it expires.", validator=Number(gte=1))
    ] = DEFAULT_TOKEN_DAYS,
    library: Annotated[
        list[str] | None,
        Parameter(help="Limit to these library IDs; repeat --library to select more."),
    ] = None,
    no_expiry: Annotated[bool, Parameter(help="Never expires.")] = False,
    username: UsernameOption = None,
    password_stdin: PasswordStdin = False,
    json_output: JsonOption = False,
    url: UrlOption = None,
) -> None:
    """Create an API token and print it once.

    Args:
        name: The token's name.
        expires_in: Days until it expires.
        library: Selected library IDs; omitted means all current user access.
        no_expiry: Never expires.
        username: Who signs in; asked for when omitted.
        password_stdin: Read the password from one line of stdin instead of prompting.
        json_output: Print JSON for scripts.
        url: Server URL (default: EXACTDOCS_URL, config).
    """

    async def work() -> None:
        """Sign in and create the token."""
        async with password_session(url, username, password_stdin=password_stdin) as api:
            await lib.token_create(
                api,
                name,
                None if no_expiry else expires_in,
                as_json=json_output,
                library_ids=library,
            )

    client.call(work())


def token_list(
    *,
    username: UsernameOption = None,
    password_stdin: PasswordStdin = False,
    json_output: JsonOption = False,
    url: UrlOption = None,
) -> None:
    """List your API tokens.

    Args:
        username: Who signs in; asked for when omitted.
        password_stdin: Read the password from one line of stdin instead of prompting.
        json_output: Print JSON for scripts.
        url: Server URL (default: EXACTDOCS_URL, config).
    """

    async def work() -> None:
        """Sign in and list the tokens."""
        async with password_session(url, username, password_stdin=password_stdin) as api:
            await lib.token_list(api, as_json=json_output)

    client.call(work())


def token_revoke(
    token_id: str,
    *,
    username: UsernameOption = None,
    password_stdin: PasswordStdin = False,
    url: UrlOption = None,
) -> None:
    """Revoke an API token by its ID (see `token list`).

    Args:
        token_id: The token's ID.
        username: Who signs in; asked for when omitted.
        password_stdin: Read the password from one line of stdin instead of prompting.
        url: Server URL (default: EXACTDOCS_URL, config).
    """

    async def work() -> None:
        """Sign in and revoke the token."""
        async with password_session(url, username, password_stdin=password_stdin) as api:
            await lib.token_revoke(api, token_id)

    client.call(work())
