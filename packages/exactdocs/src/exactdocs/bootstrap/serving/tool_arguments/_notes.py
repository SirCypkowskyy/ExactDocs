"""The notes of what was changed, in a tool's result and declared in its output schema."""

from collections.abc import Sequence

from fastmcp.tools import Tool, ToolResult
from mcp import types as mt

from exactdocs.bootstrap.serving.constants import NOTES, NOTES_SCHEMA


def with_notes(result: ToolResult, notes: Sequence[str], *, structured: bool) -> ToolResult:
    """Add the notes to a result: a last text block, and ``notes`` in its structured content.

    The notes the tool's answer carries itself (its structured ``notes``) follow the middleware's,
    in the text block and in ``notes``.

    Args:
        result: The tool's result.
        notes: What was changed in the arguments.
        structured: Whether the tool has an output schema (that declares ``notes``).

    Returns:
        The result with the notes; as it is when there are none.
    """
    data = result.structured_content
    told = data.get(NOTES) if isinstance(data, dict) else None
    own = [str(note) for note in told] if isinstance(told, list) else []
    every = [*notes, *own]
    if not every:
        return result
    content = [*result.content, mt.TextContent(type="text", text="Notes: " + " ".join(every))]
    if isinstance(data, dict) and (structured or own):
        data = {**data, NOTES: every}
    return ToolResult(content=content, structured_content=data, meta=result.meta)


def noted(tool: Tool) -> Tool:
    """Declare the optional ``notes`` in a tool's output schema, when it has one of objects.

    Args:
        tool: The tool as registered.

    Returns:
        A copy whose output schema has ``notes``; the tool itself when it has no such schema.
    """
    schema = tool.output_schema
    if not schema or "properties" not in schema:
        return tool
    properties = {**schema["properties"], NOTES: dict(NOTES_SCHEMA)}
    return tool.model_copy(update={"output_schema": {**schema, "properties": properties}})
