"""The two ASGI callables Starlette's Host check is asked with."""

from starlette.types import Message, Receive, Scope, Send

from exactdocs.bootstrap.serving.constants import HOST_TRUSTED


async def mark_trusted(scope: Scope, receive: Receive, send: Send) -> None:
    """Record that the Host check let the request through (it then sends nothing).

    Args:
        scope: The scope copy the check was given.
        receive: Unused.
        send: Unused.
    """
    del receive, send
    scope[HOST_TRUSTED] = True


async def discard(message: Message) -> None:
    """Swallow the Host check's refusal: a probe is answered either way.

    Args:
        message: The ASGI message, dropped.
    """
    del message
