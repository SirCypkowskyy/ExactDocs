"""Login commands."""

import getpass
import os
import sys
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from typing import Annotated

from cyclopts import Parameter
from cyclopts.validators import Number

from exactdocs.bootstrap.cli import library as lib
from exactdocs.bootstrap.cli.client import (
    ApiClient,
    ClientConfig,
    ClientError,
    config_path,
    forget,
    machine_name,
    normalize_url,
    resolve_url,
    store,
)
from exactdocs.bootstrap.cli.commands.registry import app
from exactdocs.bootstrap.cli.commands.remote.options import call_remote
from exactdocs.bootstrap.cli.constants import (
    DEFAULT_TOKEN_DAYS,
)
from exactdocs.bootstrap.cli.library import exit_code


@app.command
def login(
    url: str | None = None,
    *,
    token: Annotated[
        str | None,
        Parameter(
            help="Use this existing API token instead of creating one. It lands in your shell "
            "history and `ps`: prefer EXACTDOCS_TOKEN or --token-stdin."
        ),
    ] = None,
    token_stdin: Annotated[
        bool, Parameter(help="Read an existing API token from one line of stdin.")
    ] = False,
    username: Annotated[str | None, Parameter(help="Asked for when omitted.")] = None,
    password_stdin: Annotated[
        bool, Parameter(help="Read the password from one line of stdin instead of prompting.")
    ] = False,
    name: Annotated[
        str | None, Parameter(help="Name of the new token (default: this machine's name).")
    ] = None,
    expires_in: Annotated[
        int, Parameter(help="Days until the new token expires.", validator=Number(gte=1))
    ] = DEFAULT_TOKEN_DAYS,
    library: Annotated[
        list[str] | None,
        Parameter(help="Limit to these library IDs; repeat --library to select more."),
    ] = None,
    no_expiry: Annotated[bool, Parameter(help="Create a token that never expires.")] = False,
) -> None:
    """Sign in to an instance and store the server URL and an API token for the other commands.

    With a token (--token, --token-stdin or EXACTDOCS_TOKEN) no new token is created and the
    expiry options do not apply. Otherwise the new token expires after 90 days unless told not to.

    Args:
        url: Server URL (default: EXACTDOCS_URL).
        token: Use this existing API token instead of creating one.
        token_stdin: Read an existing API token from one line of stdin.
        username: Who signs in; asked for when omitted.
        password_stdin: Read the password from one line of stdin instead of prompting.
        name: Name of the new token (default: this machine's name).
        expires_in: Days until the new token expires.
        library: Selected library IDs; omitted means all current user access.
        no_expiry: Create a token that never expires.

    Raises:
        SystemExit: The URL is not usable, or stdin holds no token.
    """
    try:
        server = normalize_url(url or os.environ.get("EXACTDOCS_URL") or "")
    except ClientError as exc:
        message = f"exactdocs: {exc}"
        raise SystemExit(message) from None
    path = config_path()
    if token_stdin:
        token = sys.stdin.readline().strip()
        if not token:
            message = "exactdocs: no token on stdin"
            raise SystemExit(message)
    token = token or os.environ.get("EXACTDOCS_TOKEN") or None
    expires_at = None if no_expiry else datetime.now(UTC) + timedelta(days=expires_in)

    async def work() -> str:
        """Check the given token, or create one with the password, then store it.

        Returns:
            What was stored, for the confirmation line.

        Raises:
            ClientError: There is no username or password to read.
        """
        async with ApiClient(server, token) as api:
            if token is None:
                try:
                    user, password = _read_login(username, password_stdin=password_stdin)
                except EOFError, KeyboardInterrupt:
                    message = "no username or password to read"
                    raise ClientError(message) from None
                grant = await api.login(
                    user, password, name or machine_name(), expires_at, library_ids=library
                )
                secret, label = (
                    grant["token"],
                    f"new token {grant['name']!r} ({grant['prefix']}...), "
                    + (f"expires {expires_at:%Y-%m-%d}" if expires_at else "no expiry"),
                )
            else:
                await api.check_token()
                secret, label = token, "the token you gave"
        store(path, ClientConfig(url=server, token=secret))
        return label

    label = call_remote(work())
    sys.stdout.write(f"Logged in to {server} with {label}; credentials stored in {path}.\n")


def _read_login(username: str | None, *, password_stdin: bool) -> tuple[str, str]:
    """Read the username (unless given) and the password, never echoing the password.

    Args:
        username: The ``--username`` flag; asked for when ``None``.
        password_stdin: Read the password from one line of stdin instead of prompting.

    Returns:
        The username and the password.

    Raises:
        EOFError: Stdin is empty, or is not a terminal to prompt on.
    """
    name = username if username is not None else input("Username: ")
    if password_stdin:
        line = sys.stdin.readline()
        if not line:
            raise EOFError
        return name, line.rstrip("\r\n")
    if not sys.stdin.isatty():
        raise EOFError
    return name, getpass.getpass("Password: ")


@app.command
def logout() -> None:
    """Forget the stored credentials (the token stays valid until revoked in the web UI)."""
    removed = forget(config_path())
    sys.stdout.write(
        "Logged out. The token is still valid on the server until you revoke it in the web UI "
        "(Tokens).\n"
        if removed
        else "Not logged in.\n"
    )


@asynccontextmanager
async def session(
    url: str | None, username: str | None, *, password_stdin: bool
) -> AsyncGenerator[ApiClient]:
    """Yield a client signed in with a password (a session), for what a token may not do.

    Setting a repository credential and managing tokens need a session: a leaked token must not
    be able to mint a successor or replace a stored credential (identity's token routes).

    Args:
        url: The ``--url`` flag, if given.
        username: Who signs in; asked for when ``None``.
        password_stdin: Read the password from one line of stdin instead of prompting.

    Yields:
        The signed-in client; the session ends when the block does.

    Raises:
        ClientError: There is no username or password to read.
    """
    server = resolve_url(url=url)
    try:
        user, password = _read_login(username, password_stdin=password_stdin)
    except EOFError, KeyboardInterrupt:
        message = "no username or password to read"
        raise ClientError(message) from None
    async with ApiClient(server) as api:
        await api.sign_in(user, password)
        try:
            yield api
        finally:
            await api.sign_out()


def read_credential(
    git_token_file: str | None, ssh_key: str | None, git_user: str | None
) -> dict | None:
    """Read a repository credential from files (never from the command line).

    Args:
        git_token_file: File holding an access token for a private https repository.
        ssh_key: File holding an SSH deploy key.
        git_user: User name that goes with the token.

    Returns:
        The API's ``credential`` object, or ``None`` when no file is given.

    Raises:
        UsageError: Both a token file and a key are given (caught: the process ends).
        SystemExit: The credential cannot be used, or both files are given.
    """
    path = git_token_file or ssh_key
    try:
        if git_token_file and ssh_key:
            message = "give --git-token-file or --ssh-key, not both"
            raise lib.UsageError(message)
        secret = lib.read_secret(path) if path else None
    except ClientError as exc:
        sys.stderr.write(f"exactdocs: {exc}\n")
        raise SystemExit(exit_code(exc)) from None
    if secret is None:
        return None
    if git_token_file:
        return {"kind": "token", "token": secret.strip()} | (
            {"username": git_user} if git_user else {}
        )
    return {"kind": "ssh_key", "private_key": secret}
