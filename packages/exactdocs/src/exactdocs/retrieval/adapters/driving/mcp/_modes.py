"""The search tools' ``mode`` argument, described from the modes the instance can run."""

from collections.abc import Sequence

from fastmcp.server.middleware import CallNext, Middleware, MiddlewareContext
from fastmcp.tools import Tool
from mcp.types import ListToolsRequest

from exactdocs.retrieval.constants._modes import MODE_SUMMARIES
from exactdocs.retrieval.models import (
    RetrievalMode,
)
from exactdocs.retrieval.ports.driving import (
    ListModes,
)


def mode_description(modes: Sequence[RetrievalMode]) -> str:
    """Describe a search tool's ``mode`` argument from the modes the instance can run (#730).

    Args:
        modes: The modes available now.

    Returns:
        How the default is chosen, then one line per mode on what it does, and what any other
        mode gets.
    """
    lines = "\n".join(f"'{mode}': {MODE_SUMMARIES[mode]}." for mode in modes)
    return (
        "Retrieval mode. Omit for the default: your account's own setting, else the library's, "
        f"else the instance's, else the best that can run. You may use:\n{lines}\n"
        "Any other mode is an error listing the ones you may use on the library (its own AI "
        "settings may add or remove some)."
    )


class ModesOnOffer(Middleware):
    """Lists only the modes the instance can run in the ``mode`` argument of the search tools.

    Roles are read at every search, so the modes on offer can change while the server runs: the
    description is built at each ``tools/list`` (one read of the instance's roles), not once at
    start-up. A library's own settings are not read: its modes can differ, and a call that names
    one it cannot run gets an error listing those it can.
    """

    def __init__(self, *, list_modes: ListModes) -> None:
        """Keep the port that lists the instance's modes.

        Args:
            list_modes: Lists the modes the instance can run now.
        """
        self._list_modes = list_modes

    async def on_list_tools(
        self,
        context: MiddlewareContext[ListToolsRequest],
        call_next: CallNext[ListToolsRequest, Sequence[Tool]],
    ) -> Sequence[Tool]:
        """Describe each tool's ``mode`` argument with the modes available now.

        Args:
            context: The listing.
            call_next: The rest of the middleware chain.

        Returns:
            The tools; those with a ``mode`` argument describe the modes on offer.
        """
        tools = await call_next(context)
        description = mode_description((await self._list_modes()).modes)
        return [_offering(tool, description) for tool in tools]


def _offering(tool: Tool, description: str) -> Tool:
    """Give a tool's ``mode`` argument its description.

    Args:
        tool: The tool as registered.
        description: What ``mode`` takes now.

    Returns:
        A copy with the description; the tool itself when it has no ``mode`` argument.
    """
    properties = tool.parameters.get("properties", {})
    if "mode" not in properties:
        return tool
    mode = {**properties["mode"], "description": description}
    parameters = {**tool.parameters, "properties": {**properties, "mode": mode}}
    return tool.model_copy(update={"parameters": parameters})
