"""Container lifecycle and error handling for local commands."""

import asyncio
from collections.abc import Coroutine

from pydantic import ValidationError

from exactdocs.bootstrap.container import Container
from exactdocs.bootstrap.errors import StartupError
from exactdocs.bootstrap.settings import Settings
from exactdocs.identity.constants import MAX_PASSWORD_LENGTH, MIN_PASSWORD_LENGTH
from exactdocs_kernel import DomainError


def run_local[T](work: Coroutine[object, object, T]) -> T:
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
        raise SystemExit(local_error(exc)) from exc
    except ValidationError as exc:
        # Pydantic's message would echo the rejected password; say only what is wrong.
        fields = ", ".join(str(error["loc"][0]) for error in exc.errors())
        message = (
            f"exactdocs: invalid {fields} "
            f"(the password needs {MIN_PASSWORD_LENGTH} to {MAX_PASSWORD_LENGTH} characters)"
        )
        raise SystemExit(message) from None
    except DomainError as exc:
        raise SystemExit(local_error(exc)) from exc


def build_container(settings: Settings) -> Container:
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
        raise SystemExit(local_error(exc)) from exc


def local_error(exc: Exception) -> str:
    """Format the diagnostic for a local command failure.

    Args:
        exc: The startup or domain failure.

    Returns:
        The failure message.
    """
    return f"exactdocs: {exc}"
