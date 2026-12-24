"""MCP adapter for the catalog. All tools are read-only.

Titles, descriptions, paths and tags come from documentation repositories: every result starts with
the kernel ``NOTICE`` field and the tool descriptions say the same. ``view_article`` is an MCP App
(Prefab UI): hosts that support MCP Apps render it, the others read its text.
"""

from exactdocs.catalog.adapters.driving.mcp._registration import register_resources, register_tools
from exactdocs.catalog.adapters.driving.mcp._resources import ArticleResources
from exactdocs.catalog.adapters.driving.mcp._uris import article_uri

__all__ = ["ArticleResources", "article_uri", "register_resources", "register_tools"]
