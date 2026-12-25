"""Building a domain command from a request."""

from collections.abc import Callable

from fastapi.exceptions import RequestValidationError
from pydantic import ValidationError


def build_command[T](build: Callable[[], T]) -> T:
    """Build a domain command; its validation errors become a 422 like the request's own.

    Args:
        build: Builds the command.

    Returns:
        The command.

    Raises:
        RequestValidationError: The command does not validate.
    """
    try:
        return build()
    except ValidationError as error:
        raise RequestValidationError(error.errors()) from error
