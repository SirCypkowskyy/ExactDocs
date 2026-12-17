"""Shared REST options, client construction and exit handling."""

import asyncio
import sys
from collections.abc import Coroutine
from typing import Annotated

from cyclopts import Parameter
from cyclopts.validators import Number

from exactdocs.bootstrap.cli import client
from exactdocs.bootstrap.cli import library as lib
from exactdocs.bootstrap.cli.client import (
    ClientConfig,
    ClientError,
)
from exactdocs.bootstrap.cli.constants import EXIT_INTERRUPTED
from exactdocs.bootstrap.cli.library import exit_code

# Every command is either local (opens the database, listed in the tests' LOCAL_COMMANDS) or a
# client of the REST API: those take `url` and `token` like the two options below, build their
# client with `api()` and run their work with `call()`. A test pins the split.
type UrlOption = Annotated[
    str | None, Parameter(help="Server URL (default: EXACTDOCS_URL, config).")
]
type TokenOption = Annotated[
    str | None,
    Parameter(help="ExactDocs API token (default: EXACTDOCS_TOKEN, config); not a git token."),
]
type CredentialTokenOption = Annotated[
    str | None,
    Parameter(
        help="ExactDocs API token (default: EXACTDOCS_TOKEN, config). Ignored when "
        "--git-token-file or --ssh-key is given: those need your password instead."
    ),
]
type WaitTimeout = Annotated[
    int,
    Parameter(
        name="--wait-timeout",
        help="With --wait: seconds to follow the import before leaving it to the server.",
        validator=Number(gte=1),
    ),
]


def call[T](work: Coroutine[object, object, T]) -> T:
    """Run a client command's work; a ``ClientError`` ends the process with its message.

    Args:
        work: The command's coroutine.

    Returns:
        What the work returned.

    Raises:
        SystemExit: The work failed (its ``exit_code``) or was interrupted.
    """
    try:
        return asyncio.run(work)
    except ClientError as exc:
        raise SystemExit(client_error(exc)) from None
    except KeyboardInterrupt:  # `--wait` has already said the job keeps running
        raise SystemExit(EXIT_INTERRUPTED) from None


def api(url: str | None = None, token: str | None = None) -> client.ApiClient:
    """Build the client for the resolved server and token (flags > environment > config file).

    Args:
        url: The ``--url`` flag, if given.
        token: The ``--token`` flag, if given.

    Returns:
        The client, not opened yet.

    Raises:
        SystemExit: No server or token is known, or the URL is not usable.
    """
    try:
        config = ClientConfig.resolve(url=url, token=token)
        return client.ApiClient(config.url, config.token)
    except ClientError as exc:
        raise SystemExit(client_error(exc)) from None


type JsonOption = Annotated[bool, Parameter(name="--json", help="Print JSON for scripts.")]
type WaitOption = Annotated[
    bool, Parameter(help="Wait for the import and show its progress (on stderr).")
]
type PasswordStdin = Annotated[
    bool, Parameter(help="Read the password from one line of stdin instead of prompting.")
]
type UsernameOption = Annotated[str | None, Parameter(help="Asked for when omitted.")]


def credential(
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
        raise SystemExit(client_error(exc)) from None
    if secret is None:
        return None
    if git_token_file:
        return {"kind": "token", "token": secret.strip()} | (
            {"username": git_user} if git_user else {}
        )
    return {"kind": "ssh_key", "private_key": secret}


def client_error(exc: ClientError) -> int:
    """Report a REST failure with its command exit code.

    Args:
        exc: The client failure.

    Returns:
        The mapped client status.
    """
    sys.stderr.write(f"exactdocs: {exc}\n")
    return exit_code(exc)
