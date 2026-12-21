"""The middleware that normalizes a tool call's arguments and reports what it changed."""

import re
from collections.abc import Mapping, Sequence
from typing import Any

from fastmcp.exceptions import ToolError
from fastmcp.server.middleware import CallNext, Middleware, MiddlewareContext
from fastmcp.tools import Tool, ToolResult
from mcp import types as mt

from exactdocs.bootstrap.serving.constants import LIBRARY_ARGUMENTS, VERSIONED_ID, LibraryArgument
from exactdocs.bootstrap.serving.tool_arguments._notes import noted, with_notes
from exactdocs.bootstrap.serving.tool_arguments._refusals import unknown_arguments
from exactdocs.bootstrap.serving.tool_arguments._values import blank, clamped
from exactdocs.retrieval.dtos import ResolveLibraryNameQuery
from exactdocs.retrieval.ports.driving import ResolveLibraryName
from exactdocs_kernel import LIBRARY_ID_PATTERN, DomainError


class LenientArguments(Middleware):
    """Normalize a tool call's arguments as the module docstring says, and report the changes."""

    def __init__(self, *, resolve_library_name: ResolveLibraryName) -> None:
        """Keep the port that resolves library names.

        Args:
            resolve_library_name: Picks the one library a name means, or says why not.
        """
        self._resolve = resolve_library_name

    async def on_call_tool(
        self,
        context: MiddlewareContext[mt.CallToolRequestParams],
        call_next: CallNext[mt.CallToolRequestParams, ToolResult],
    ) -> ToolResult:
        """Normalize the arguments, call the tool, and add the notes to its result.

        Args:
            context: The tool call.
            call_next: The rest of the middleware chain and the tool.

        Returns:
            The tool's result, with the notes when an argument was changed.
        """
        server = context.fastmcp_context.fastmcp if context.fastmcp_context else None
        tool = await server.get_tool(context.message.name) if server is not None else None
        if tool is None:  # an unknown tool: FastMCP says so
            return await call_next(context)
        arguments, notes = await self.normalized(tool, dict(context.message.arguments or {}))
        message = context.message.model_copy(update={"arguments": arguments})
        result = await call_next(context.copy(message=message))
        return with_notes(result, notes, structured=tool.output_schema is not None)

    async def on_list_tools(
        self,
        context: MiddlewareContext[mt.ListToolsRequest],
        call_next: CallNext[mt.ListToolsRequest, Sequence[Tool]],
    ) -> Sequence[Tool]:
        """Declare ``notes`` in every structured tool's output schema.

        Args:
            context: The listing.
            call_next: The rest of the middleware chain.

        Returns:
            The tools, each output schema with an optional ``notes`` property.
        """
        return [noted(tool) for tool in await call_next(context)]

    async def normalized(
        self, tool: Tool, arguments: Mapping[str, Any]
    ) -> tuple[dict[str, Any], list[str]]:
        """Return the arguments the tool gets, and a note for each one changed on the way.

        Args:
            tool: The tool called, with its input schema.
            arguments: The arguments as the client sent them.

        Returns:
            The arguments to validate, and the notes.

        Raises:
            ToolError: An argument the tool does not have, or a library name that names no
                library or several (with the domain error as the cause).
        """
        properties: Mapping[str, Mapping[str, Any]] = tool.parameters.get("properties", {})
        required = set(tool.parameters.get("required", []))
        unknown = sorted(set(arguments) - set(properties))
        if unknown:
            raise ToolError(unknown_arguments(tool.name, unknown, properties, required))
        kept = {
            name: value
            for name, value in arguments.items()
            if name in required or not blank(value)  # an empty optional one: not given
        }
        notes: list[str] = []
        for name, value in kept.items():
            number, note = clamped(name, value, properties[name])
            kept[name] = number
            notes += [note] if note else []
        for name in sorted(LIBRARY_ARGUMENTS.intersection(kept)):
            notes += await self._library(name, kept, properties)
        return kept, notes

    async def _library(
        self, name: LibraryArgument, arguments: dict[str, Any], properties: Mapping[str, object]
    ) -> list[str]:
        """Put the library's ID in place of a name, in ``arguments``; split a versioned ID.

        Args:
            name: ``library`` or ``libraryId``.
            arguments: The call's arguments, changed in place.
            properties: The tool's arguments, to know whether it takes a ``ref``.

        Returns:
            The notes of what was changed; none when the argument was an ID already.

        Raises:
            ToolError: No library or several match the name; the domain error is the cause.
        """
        value = arguments[name]
        if not isinstance(value, str):
            return []  # left to validation
        text = value.strip()
        if name == "libraryId" and text.startswith("/"):
            return []  # an ID, with or without its version: query-docs reads it
        if re.fullmatch(LIBRARY_ID_PATTERN, text):
            arguments[name] = text
            return []
        versioned = VERSIONED_ID.fullmatch(text)
        if versioned and "ref" in properties and "ref" not in arguments:
            arguments[name], arguments["ref"] = versioned.group(1), versioned.group(2)
            note = (
                f"{name} {text!r} holds a version: used {versioned.group(1)!r} at ref "
                f"{versioned.group(2)!r}."
            )
            return [note]
        try:
            found = await self._resolve(ResolveLibraryNameQuery(name=text))
        except DomainError as error:
            raise ToolError(str(error)) from error
        arguments[name] = found.id
        return [f"{name} {text!r} is a name, not an ID: resolved to {found.id!r}."]
