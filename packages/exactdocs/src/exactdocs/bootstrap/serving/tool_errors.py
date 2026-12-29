"""What an agent reads when a tool or a resource fails (#1200)."""

import logging
import secrets
import sqlite3
from typing import Any
from urllib.parse import parse_qs, urlsplit

from fastmcp.exceptions import DisabledError, FastMCPError, ResourceError, ToolError
from fastmcp.exceptions import NotFoundError as UnknownToolError
from fastmcp.server.middleware import CallNext, Middleware, MiddlewareContext
from mcp.shared.exceptions import MCPError
from sqlalchemy.exc import DBAPIError, OperationalError
from sqlalchemy.exc import TimeoutError as PoolTimeoutError

from exactdocs.bootstrap.constants import RESOURCE_NOT_FOUND
from exactdocs.bootstrap.serving.constants import (
    INTERNAL_TOOL_ERROR,
    PASSING_SQLITE_CODES,
    PASSING_SQLSTATES,
    REQUEST_ID_BYTES,
    UNAVAILABLE_TOOL_ERROR,
)
from exactdocs_kernel import BusyError, DomainError, NotFoundError

logger = logging.getLogger(__name__)


class DomainErrorsAsToolErrors(Middleware):
    """Expected business errors reach the agent as tool errors with their message.

    Everything else is masked (``mask_error_details``), so internals never leak to clients; a
    failed tool still says whether to try again, and a reference to its log line (#1200).
    """

    async def on_call_tool(
        self, context: MiddlewareContext[Any], call_next: CallNext[Any, Any]
    ) -> Any:  # ruff: ignore[any-type]
        """Turn a masked error caused by a ``DomainError`` into a ``ToolError`` with its message.

        Args:
            context: The tool call.
            call_next: The rest of the middleware chain and the tool.

        Returns:
            The tool's result.

        Raises:
            ToolError: The tool failed; with the domain error's code and message when that caused
                it, with whether to try again and a log reference when another error did.
        """
        try:
            return await call_next(context)
        except ToolError as exc:
            # FastMCP has already wrapped the tool's exception (masked); the original is the cause.
            if exc.__cause__ is None:  # the tool's own words for the agent
                raise
            cause = exc.__cause__
        except Exception as exc:
            # Raised before the tool ran, e.g. while a library's name was looked up.
            if isinstance(exc, FastMCPError | UnknownToolError | DisabledError | MCPError):
                raise  # FastMCP answers these itself
            cause = exc
        if not isinstance(cause, DomainError):
            raise ToolError(self._unexpected(context.message.name, cause)) from cause
        message = f"{cause.code}: {cause}"
        if isinstance(cause, BusyError):  # e.g. `preview_busy: try again in 5 s`
            message = f"{cause.code}: try again in {cause.retry_after} s"
        raise ToolError(message) from cause

    async def on_read_resource(
        self, context: MiddlewareContext[Any], call_next: CallNext[Any, Any]
    ) -> Any:  # ruff: ignore[any-type]
        """Refuse a repeated ``ref``; give a domain error its message, a missing one -32002.

        Args:
            context: The resource read.
            call_next: The rest of the middleware chain and the resource.

        Returns:
            The resource's contents.

        Raises:
            ResourceError: ``ref`` is given more than once, or the read failed (with the domain
                error's code and message when that caused it, masked otherwise).
            MCPError: The resource does not exist (``RESOURCE_NOT_FOUND``).
        """
        uri = str(context.message.uri)
        if len(parse_qs(urlsplit(uri).query).get("ref", [])) > 1:
            msg = "ref given more than once"
            raise ResourceError(msg)
        try:
            return await call_next(context)
        except ResourceError as exc:
            cause = exc.__cause__
            if not isinstance(cause, DomainError):
                raise
            message = f"{cause.code}: {cause}"
            if isinstance(cause, NotFoundError):  # MCP's "resource not found"
                raise MCPError(
                    code=RESOURCE_NOT_FOUND, message=message, data={"uri": uri}
                ) from cause
            raise ResourceError(message) from cause

    @classmethod
    def _unexpected(cls, tool: str, error: BaseException) -> str:
        """Log an unexpected failure under a reference and say whether to call the tool again.

        The error's own text stays in the log: it may hold internals (SQL, paths, addresses).

        Args:
            tool: The tool's name.
            error: What the tool raised.

        Returns:
            A code, the advice and the reference, for the agent.
        """
        reference = secrets.token_hex(REQUEST_ID_BYTES)
        passing = cls._is_passing(error)
        logger.error(
            "tool %s failed (reference %s, %s)",
            tool,
            reference,
            "passing" if passing else "unexpected",
            exc_info=error,
        )
        text = UNAVAILABLE_TOOL_ERROR if passing else INTERNAL_TOOL_ERROR
        return text.format(reference=reference)

    @classmethod
    def _is_passing(cls, error: BaseException) -> bool:
        """Tell whether the same call may work in a moment: a timeout, or a busy or lost database.

        Args:
            error: What the tool raised; its causes are looked at too, but not an error it was
                merely raised after (``__context__``): a bug in a fallback fails every time.

        Returns:
            True when an error of the chain is a passing one; for a group, when each of its
            errors is.
        """
        seen: set[int] = set()
        link: BaseException | None = error
        while link is not None and id(link) not in seen:
            seen.add(id(link))
            if isinstance(link, BaseExceptionGroup):
                return all(cls._is_passing(member) for member in link.exceptions)
            if isinstance(link, TimeoutError | ConnectionError | PoolTimeoutError):
                return True
            if isinstance(link, DBAPIError) and link.connection_invalidated:
                return True
            if isinstance(link, sqlite3.Error):
                return getattr(link, "sqlite_errorcode", 0) & 0xFF in PASSING_SQLITE_CODES
            if isinstance(link, OperationalError) and not isinstance(link.orig, sqlite3.Error):
                # PostgreSQL; a connection that could not be made has no SQLSTATE
                state = getattr(link.orig, "sqlstate", None)
                return state is None or state in PASSING_SQLSTATES
            link = link.__cause__
        return False
