"""MCP adapter for retrieval. All tools are read-only.

``view_search`` is an MCP App (Prefab UI): hosts that support MCP Apps render it, the others read
its text.
"""

from exactdocs.retrieval.adapters.driving.mcp._registration import register_tools
from exactdocs.retrieval.adapters.driving.mcp._text import format_search, search_packing

__all__ = ["format_search", "register_tools", "search_packing"]
