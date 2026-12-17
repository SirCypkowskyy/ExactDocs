"""Local account management."""

import getpass
import sys
from typing import Annotated

from cyclopts import Parameter
from pydantic import SecretStr

from exactdocs.bootstrap.cli.commands.registry import admin, user
from exactdocs.bootstrap.cli.commands.runtime import build_container, run_local
from exactdocs.bootstrap.settings import Settings
from exactdocs.identity.dtos import (
    CreateFirstAdminCommand,
    CreateUserCommand,
    PasswordReset,
    ResetPasswordCommand,
    SetUserDisabledCommand,
    UserSummary,
)


@admin.command
def create(
    *,
    username: Annotated[str | None, Parameter(help="Asked for when omitted.")] = None,
    password_stdin: Annotated[
        bool, Parameter(help="Read the password from one line of stdin instead of prompting.")
    ] = False,
) -> None:
    """Create the first admin account (only while no account exists).

    Args:
        username: Asked for when omitted.
        password_stdin: Read the password from one line of stdin instead of prompting.
    """
    name, password = _read_credentials(username, password_stdin=password_stdin)
    created = run_local(_create_first_admin(Settings(), name, password))
    sys.stdout.write(f"Created admin {created!r}.\n")


@admin.command
def reset_password(
    *,
    username: Annotated[str | None, Parameter(help="Asked for when omitted.")] = None,
    password_stdin: Annotated[
        bool, Parameter(help="Read the new password from one line of stdin instead of prompting.")
    ] = False,
) -> None:
    """Set a new password for an account and sign it out everywhere (lost-password recovery).

    Args:
        username: Asked for when omitted.
        password_stdin: Read the new password from one line of stdin instead of prompting.
    """
    name, password = _read_credentials(username, password_stdin=password_stdin, new=True)
    _report_reset(run_local(_reset_password(Settings(), name, password)))


def _report_reset(reset: PasswordReset) -> None:
    """Say that a password changed, and warn when the sign-in throttle was not cleared.

    Args:
        reset: The outcome of the reset.
    """
    sys.stdout.write(f"Password of {reset.account.username!r} changed; all its sessions ended.\n")
    if reset.throttle != "cleared":
        cause = "was busy" if reset.throttle == "busy" else "failed"
        sys.stderr.write(
            f"exactdocs: warning: the password was changed, but the sign-in throttle {cause}, "
            "so its count or the addresses it remembers for this username may not have been "
            "reset: sign-ins may stay throttled (429) until Retry-After passes, and an address "
            "that signed in with the old password may still skip the username's count. Run the "
            "command again to retry (that is safe), or wait.\n"
        )


@user.command(name="create")
def user_create(
    username: Annotated[str | None, Parameter(help="Asked for when omitted.")] = None,
    /,
    *,
    password_stdin: Annotated[
        bool, Parameter(help="Read the password from one line of stdin instead of prompting.")
    ] = False,
    operator: Annotated[
        bool, Parameter(help="Make the account an admin, who also manages accounts.")
    ] = False,
) -> None:
    """Create a local user account (after the setup; the first account is the admin).

    Args:
        username: Asked for when omitted.
        password_stdin: Read the password from one line of stdin instead of prompting.
        operator: Make the account an admin, who also manages accounts.
    """
    name, password = _read_credentials(username, password_stdin=password_stdin)
    created = run_local(_create_user(Settings(), name, password, operator=operator))
    sys.stdout.write(f"Created {'admin' if operator else 'user'} {created.username!r}.\n")


@user.command(name="disable")
def user_disable(username: str, /) -> None:
    """Disable an account: it cannot sign in, its sessions end and its API tokens are revoked.

    Args:
        username: The account's username.
    """
    command = SetUserDisabledCommand(username=username, disabled=True)
    changed = run_local(_set_user_disabled(Settings(), command))
    sys.stdout.write(
        f"Disabled {changed.username!r}; its sessions ended and its API tokens were revoked.\n"
    )


@user.command(name="enable")
def user_enable(username: str, /) -> None:
    """Let a disabled account sign in again, with its password unchanged.

    Args:
        username: The account's username.
    """
    command = SetUserDisabledCommand(username=username, disabled=False)
    changed = run_local(_set_user_disabled(Settings(), command))
    sys.stdout.write(f"Enabled {changed.username!r}.\n")


@user.command(name="reset-password")
def user_reset_password(
    username: Annotated[str | None, Parameter(help="Asked for when omitted.")] = None,
    /,
    *,
    password_stdin: Annotated[
        bool, Parameter(help="Read the new password from one line of stdin instead of prompting.")
    ] = False,
) -> None:
    """Set a new password for an account and sign it out everywhere.

    Args:
        username: Asked for when omitted.
        password_stdin: Read the new password from one line of stdin instead of prompting.
    """
    name, password = _read_credentials(username, password_stdin=password_stdin, new=True)
    _report_reset(run_local(_reset_password(Settings(), name, password)))


def _read_credentials(
    username: str | None, *, password_stdin: bool, new: bool = False
) -> tuple[str, str]:
    """Read the username (unless given) and a password for a local admin command.

    Args:
        username: The ``--username`` flag; asked for when ``None``.
        password_stdin: Read the password from one line of stdin instead of prompting.
        new: The password is a new one (prompted for as such).

    Returns:
        The username and the password.

    Raises:
        SystemExit: There is no username or password to read.
    """
    try:
        name = username if username is not None else input("Username: ")
        return name, _read_password(from_stdin=password_stdin, new=new)
    except EOFError, KeyboardInterrupt:
        message = (
            "exactdocs: no username or password to read; run it in a terminal, "
            "or pass --username and --password-stdin"
        )
        raise SystemExit(message) from None


async def _create_first_admin(settings: Settings, username: str, password: str) -> str:
    """Create the first admin in the local database.

    Args:
        settings: The server's settings.
        username: The admin's username.
        password: The admin's password.

    Returns:
        The username as stored (normalized).
    """
    container = build_container(settings)
    async with container.running(jobs=False):  # the server runs the jobs
        command = CreateFirstAdminCommand(username=username, password=SecretStr(password))
        return (await container.identity.create_first_admin(command)).username


async def _reset_password(settings: Settings, username: str, password: str) -> PasswordReset:
    """Reset an account's password in the local database.

    Args:
        settings: The server's settings.
        username: The account's username.
        password: The new password.

    Returns:
        The account, and whether its sign-in throttle was cleared.
    """
    container = build_container(settings)
    async with container.running(jobs=False):  # the server runs the jobs
        command = ResetPasswordCommand(username=username, password=SecretStr(password))
        return await container.identity.reset_password(command)


async def _create_user(
    settings: Settings, username: str, password: str, *, operator: bool
) -> UserSummary:
    """Create a local user account in the local database.

    Args:
        settings: The server's settings.
        username: The account's username.
        password: The account's password.
        operator: Make the account an admin.

    Returns:
        The new account, its username as stored (normalized).
    """
    # Built in here, so `run_local` turns a refused password into a message that does not echo it.
    command = CreateUserCommand(
        username=username, password=SecretStr(password), role="admin" if operator else "user"
    )
    container = build_container(settings)
    async with container.running(jobs=False):  # the server runs the jobs
        return await container.identity.create_user(command)


async def _set_user_disabled(settings: Settings, command: SetUserDisabledCommand) -> UserSummary:
    """Disable or enable an account in the local database.

    Args:
        settings: The server's settings.
        command: The account and what to do.

    Returns:
        The account as it is now.
    """
    container = build_container(settings)
    async with container.running(jobs=False):  # the server runs the jobs
        return await container.identity.set_user_disabled(command)


def _read_password(*, from_stdin: bool, new: bool = False) -> str:
    """Read a password from stdin or the terminal; a prompted one is asked for twice.

    Args:
        from_stdin: Read one line of stdin instead of prompting.
        new: Prompt for a new password.

    Returns:
        The password.

    Raises:
        EOFError: Stdin is empty, or is not a terminal to prompt on.
        SystemExit: The two prompted passwords differ.
    """
    if from_stdin:
        line = sys.stdin.readline()
        if not line:
            raise EOFError
        return line.rstrip("\r\n")
    if not sys.stdin.isatty():
        raise EOFError  # getpass would echo the password it reads from a pipe
    password = getpass.getpass("New password: " if new else "Password: ")
    if getpass.getpass("Repeat password: ") != password:
        message = "exactdocs: the passwords differ"
        raise SystemExit(message)
    return password
