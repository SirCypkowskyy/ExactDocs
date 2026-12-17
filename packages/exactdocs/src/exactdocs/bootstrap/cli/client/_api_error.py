"""Translate REST failures into printable diagnostics."""

from exactdocs.bootstrap.cli.client._display import printable
from exactdocs.bootstrap.cli.client._error import ClientError
from exactdocs.bootstrap.cli.constants import (
    FRIENDLY,
)


class ApiError(ClientError):
    """The server answered with its error shape; ``code`` is the stable machine code."""

    def __init__(
        self,
        status: int,
        code: str,
        detail: str,
        fields: tuple[str, ...] = (),
        retry_after: int | None = None,
    ) -> None:
        """Build the message to print from the server's error.

        Args:
            status: The HTTP status.
            code: The stable machine code (``ErrorResponse.error``).
            detail: The server's message.
            fields: The invalid request fields, as dotted paths.
            retry_after: Seconds to wait before trying again, when the server said.
        """
        self.status = status
        self.code = code
        self.detail = printable(detail)
        self.retry_after = retry_after
        text = FRIENDLY.get(code) or self.detail or f"the server answered HTTP {status}"
        if retry_after is not None:
            text += f" (in {retry_after} seconds)"
        if fields:
            text += f" (invalid: {printable(', '.join(fields))})"
        super().__init__(text)
