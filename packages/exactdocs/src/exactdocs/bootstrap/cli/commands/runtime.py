"""Runtime commands."""

import asyncio
import getpass
import sys
from collections.abc import AsyncGenerator, Coroutine
from contextlib import asynccontextmanager

from pydantic import ValidationError

from exactdocs.bootstrap.container import Container
from exactdocs.bootstrap.errors import StartupError
from exactdocs.bootstrap.settings import Settings
from exactdocs.identity.constants import MAX_PASSWORD_LENGTH, MIN_PASSWORD_LENGTH
from exactdocs_kernel import DomainError


def _run[T](work: Coroutine[object, object, T]) -> T:
    """Run a command's work, turning bad input and domain errors into a one-line exit.

    Args:
        work: The command's coroutine.

    Returns:
        What the work returned.

    Raises:
        SystemExit: The input is invalid (the password is never echoed), a domain error, or the
            instance cannot start (a move to PostgreSQL holds it, an old database...).
    """
    try:
        return asyncio.run(work)
    except StartupError as exc:
        message = f"exactdocs: {exc}"
        raise SystemExit(message) from exc
    except ValidationError as exc:
        # Pydantic's message would echo the rejected password; say only what is wrong.
        fields = ", ".join(str(error["loc"][0]) for error in exc.errors())
        message = (
            f"exactdocs: invalid {fields} "
            f"(the password needs {MIN_PASSWORD_LENGTH} to {MAX_PASSWORD_LENGTH} characters)"
        )
        raise SystemExit(message) from None
    except DomainError as exc:
        message = f"exactdocs: {exc}"
        raise SystemExit(message) from exc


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


@asynccontextmanager
async def _started(container: Container) -> AsyncGenerator[None]:
    """Run the container without its job worker; a start that fails ends with its message.

    Args:
        container: The container.

    Yields:
        Control while it runs.

    Raises:
        SystemExit: It cannot start (a backend that does not answer, an old database...).
    """
    try:
        async with container.running(jobs=False):  # migrates first, as `serve` would
            yield
    except StartupError as exc:
        message = f"exactdocs: {exc}"
        raise SystemExit(message) from exc


def _build(settings: Settings) -> Container:
    """Build the container; an unusable data directory ends the process with a clear message.

    Args:
        settings: The server's settings.

    Returns:
        The container, not running yet.

    Raises:
        SystemExit: The instance cannot start with these settings.
    """
    try:
        return Container.build(settings)
    except StartupError as exc:
        message = f"exactdocs: {exc}"
        raise SystemExit(message) from exc
