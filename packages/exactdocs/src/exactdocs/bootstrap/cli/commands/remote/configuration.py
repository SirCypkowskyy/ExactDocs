"""Configuration commands."""

import sys
from typing import Annotated

from cyclopts import Parameter
from cyclopts.validators import Number

from exactdocs.bootstrap.cli import library as lib
from exactdocs.bootstrap.cli.client import (
    ClientConfig,
    resolve_url,
)
from exactdocs.bootstrap.cli.commands.registry import app
from exactdocs.bootstrap.cli.commands.remote.login import session
from exactdocs.bootstrap.cli.commands.remote.options import TokenOption, UrlOption, call_remote
from exactdocs.bootstrap.cli.constants import (
    CLIENTS,
    DEFAULT_TOKEN_DAYS,
    EXIT_USAGE,
)
from exactdocs.bootstrap.cli.mcp_config import Client, render
from exactdocs.bootstrap.constants import SKILL_PATH


def _config_conflict(
    *,
    stdio: bool,
    show_token: bool,
    new_token: bool,
    token: str | None,
    needs_new_token: dict[str, bool],
) -> str | None:
    """Return the first flag combination `config` refuses, as a message, or ``None``.

    Args:
        stdio: ``--stdio`` is given.
        show_token: ``--show-token`` is given.
        new_token: ``--new-token`` is given.
        token: The ``--token`` flag.
        needs_new_token: Each flag that needs ``--new-token``, and whether it is given.

    Returns:
        What is wrong, or ``None`` when the combination is fine.
    """
    if stdio and (show_token or new_token):
        return "--stdio needs no token"
    if show_token and new_token:
        return "--show-token and --new-token exclude each other"
    if new_token and token is not None:
        return "--token is not used with --new-token"
    if not new_token:
        for flag, given in needs_new_token.items():
            if given:
                return f"{flag} needs --new-token"
    return None


@app.command
def config(
    *,
    client: Annotated[Client, Parameter(help=f"MCP client: {', '.join(CLIENTS)}.")],
    stdio: Annotated[
        bool, Parameter(help="Local read-only `serve --stdio` instead of HTTP with a token.")
    ] = False,
    url: UrlOption = None,
    token: TokenOption = None,
    show_token: Annotated[
        bool,
        Parameter(
            help="Write your real API token (EXACTDOCS_TOKEN, --token or the login) into the "
            "snippet. Without it the snippet refers to EXACTDOCS_TOKEN or asks for the token."
        ),
    ] = False,
    new_token: Annotated[
        bool,
        Parameter(
            help="Create a token for this client (asks for your password) and write it into the "
            "snippet; revoking it later affects only this client."
        ),
    ] = False,
    name: Annotated[
        str | None, Parameter(help="With --new-token: its name (default: mcp-<client>).")
    ] = None,
    expires_in: Annotated[
        int | None,
        Parameter(
            help=f"With --new-token: days until it expires (default {DEFAULT_TOKEN_DAYS}; "
            "for a token that never expires use `token create --no-expiry`).",
            validator=Number(gte=1),
        ),
    ] = None,
    username: Annotated[
        str | None, Parameter(help="With --new-token: who signs in (asked for when omitted).")
    ] = None,
    password_stdin: Annotated[
        bool, Parameter(help="With --new-token: read the password from one line of stdin.")
    ] = False,
) -> None:
    """Print a ready-to-paste MCP config for a client, never containing the token unless asked.

    Args:
        client: The MCP client.
        stdio: Local read-only `serve --stdio` instead of HTTP with a token.
        url: Server URL (default: EXACTDOCS_URL, config).
        token: ExactDocs API token (default: EXACTDOCS_TOKEN, config); not a git token.
        show_token: Write your real API token into the snippet.
        new_token: Create a token for this client (asks for your password) and write it in.
        name: With --new-token: its name (default: mcp-<client>).
        expires_in: With --new-token: days until it expires.
        username: With --new-token: who signs in (asked for when omitted).
        password_stdin: With --new-token: read the password from one line of stdin.

    Raises:
        SystemExit: The flags conflict.
    """
    conflict = _config_conflict(
        stdio=stdio,
        show_token=show_token,
        new_token=new_token,
        token=token,
        needs_new_token={
            "--name": name is not None,
            "--expires-in": expires_in is not None,
            "--username": username is not None,
            "--password-stdin": password_stdin,
        },
    )
    if conflict:
        sys.stderr.write(f"exactdocs: {conflict}\n")
        raise SystemExit(EXIT_USAGE)

    async def work() -> tuple[str, str | None]:
        """Find the server URL and the token to write, creating one with --new-token.

        Returns:
            The server URL (empty with --stdio) and the token, or ``None`` for a placeholder.
        """
        if stdio:
            return "", None  # no URL involved
        if new_token:
            async with session(url, username, password_stdin=password_stdin) as api:
                grant = await lib.create_token(
                    api, name or f"mcp-{client}", expires_in or DEFAULT_TOKEN_DAYS
                )
                sys.stderr.write(
                    lib.printable(
                        f"exactdocs: created token {grant['name']!r} ({grant['id']}); "
                        f'revoke it with "exactdocs token revoke {grant["id"]}"'
                    )
                    + "\n"
                )
                return api.url, grant["token"]
        if show_token:
            resolved = ClientConfig.resolve(url=url, token=token)
            return resolved.url, resolved.token
        return resolve_url(url=url), None

    server, secret = call_remote(work())
    if secret:
        sys.stderr.write(
            "exactdocs: this snippet contains your API token; do not commit the file it goes into\n"
        )
    sys.stdout.write(render(client, mcp_url=f"{server}/mcp", token=secret, stdio=stdio))


@app.command
def skill() -> None:
    """Print the agent usage skill (SKILL.md) to save as `exactdocs/SKILL.md` in a skills folder."""
    sys.stdout.write(SKILL_PATH.read_text(encoding="utf-8"))
