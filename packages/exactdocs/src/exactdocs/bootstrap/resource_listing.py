"""``ExactDocsMCP``: the MCP server class that pages ``resources/list`` stably."""

import base64

from fastmcp import FastMCP
from mcp.server.context import ServerRequestContext
from mcp.shared.exceptions import MCPError
from mcp.types import INVALID_PARAMS, ListResourcesResult, PaginatedRequestParams

from exactdocs.catalog.adapters.driving import mcp as catalog_mcp
from exactdocs.catalog.constants import MAX_LISTED_RESOURCES, RESOURCE_PAGE_SIZE


class ExactDocsMCP(FastMCP):
    """FastMCP with a stable ``resources/list``: a keyset cursor and a ``truncated`` marker.

    FastMCP's own cursor is an offset into a list rebuilt per request, so an insert between two
    pages repeats items. Here the cursor is the URI of the last item sent; the next page is the
    items sorted after it. ``_on_list_resources`` is FastMCP's private handler hook.
    """

    listing: catalog_mcp.ArticleResources

    async def _on_list_resources(
        self, ctx: ServerRequestContext, params: PaginatedRequestParams | None
    ) -> ListResourcesResult:
        """List one page of resources, sorted by URI, after the URI the cursor holds.

        Args:
            ctx: The MCP request context.
            params: The request's parameters, with the cursor from the previous page, if any.

        Returns:
            The page, the next page's cursor if there is one, and ``truncated`` in ``_meta``.

        Raises:
            MCPError: The cursor is not one this server gave out (``INVALID_PARAMS``).
        """
        full = await super()._on_list_resources(ctx, None)  # unpaged: no list_page_size is set
        after = None
        if params and params.cursor:
            try:
                after = base64.urlsafe_b64decode(params.cursor.encode()).decode()
            except ValueError as exc:
                raise MCPError(code=INVALID_PARAMS, message="invalid cursor") from exc
        items = sorted(
            (r for r in full.resources if after is None or str(r.uri) > after),
            key=lambda r: str(r.uri),
        )
        page = items[:RESOURCE_PAGE_SIZE]
        more = len(items) > len(page)
        return ListResourcesResult(
            resources=page,
            next_cursor=base64.urlsafe_b64encode(str(page[-1].uri).encode()).decode()
            if more
            else None,
            meta={
                "truncated": self.listing.truncated,
                "max_resources": MAX_LISTED_RESOURCES,
            },
        )
