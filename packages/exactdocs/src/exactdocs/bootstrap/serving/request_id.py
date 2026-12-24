"""The ID of one HTTP request: made here, sent in ``X-Request-Id`` and written to the log."""

import secrets
from dataclasses import dataclass

from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from exactdocs.bootstrap.serving.constants import REQUEST_ID_BYTES, REQUEST_ID_HEADER


@dataclass(frozen=True, slots=True)  # conventions: allow-positional -- middleware
class RequestId:
    """Give every HTTP request a random ID (``request.state.request_id``).

    It goes in the answer's ``X-Request-Id`` header, over any the app set, and as a note on an
    unhandled error, so whatever logs the traceback (uvicorn) logs the ID with it. A value sent by
    the client is ignored. ``rest.add_error_handlers`` adds it, outside every other middleware.
    """

    app: ASGIApp
    """The wrapped app."""

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Serve the request with an ID of its own.

        Args:
            scope: The ASGI scope.
            receive: The ASGI receive channel.
            send: The ASGI send channel.
        """
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        request_id = secrets.token_hex(REQUEST_ID_BYTES)
        # In place, not on a copy: the handler of unhandled errors runs outside this middleware.
        scope.setdefault("state", {})["request_id"] = request_id

        async def send_with_id(message: Message) -> None:
            """Add the header to the start of the answer.

            Args:
                message: The ASGI message.
            """
            if message["type"] == "http.response.start":
                MutableHeaders(scope=message)[REQUEST_ID_HEADER] = request_id
            await send(message)

        try:
            await self.app(scope, receive, send_with_id)
        except Exception as error:
            error.add_note(f"Request ID: {request_id}")
            raise
