"""Registers retrieval's tools on an MCP server."""

from collections.abc import Callable
from typing import Annotated

from fastmcp import FastMCP
from fastmcp.apps.config import AppConfig
from mcp.types import ToolAnnotations
from pydantic import Field

from exactdocs.retrieval.adapters.driving.mcp._arguments import PathPrefix, SearchLimit
from exactdocs.retrieval.adapters.driving.mcp._context7 import register_context7_tools
from exactdocs.retrieval.adapters.driving.mcp._modes import ModesOnOffer
from exactdocs.retrieval.adapters.driving.mcp._reading import register_reading_tools
from exactdocs.retrieval.adapters.driving.mcp._searching import register_search_tools
from exactdocs.retrieval.constants._queries import (
    MAX_QUERY,
    MAX_TAGS,
)
from exactdocs.retrieval.dtos import (
    SearchAllQuery,
    SearchAllToolResult,
    Tag,
)
from exactdocs.retrieval.models import (
    TagMatch,
)
from exactdocs.retrieval.ports.driving import (
    ArticleOutline,
    ListModes,
    QueryDocs,
    ReadChunk,
    ResolveLibraryId,
    SearchAllLibraries,
    SearchDocsText,
)
from exactdocs_kernel import LIBRARY_ARGUMENT, MAX_NAME, TOOL_HINTS


def register_tools(
    mcp: FastMCP,
    *,
    search_docs_text: SearchDocsText,
    search_all_libraries: SearchAllLibraries,
    read_chunk: ReadChunk,
    article_outline: ArticleOutline,
    resolve_library_id: ResolveLibraryId,
    query_docs: QueryDocs,
    list_modes: ListModes,
    caller: Callable[[], str | None],
    app: AppConfig,
) -> None:
    """Register retrieval's MCP tools on ``mcp``.

    ``caller`` names the account of the current request (its API token's), ``None`` over stdio:
    its LLM searches are rate limited and its spend counted to it.

    Args:
        mcp: The server to register the tools on.
        search_docs_text: Searches one version, with the chunks for the text.
        search_all_libraries: Searches the default version of every library.
        read_chunk: Reads one chunk.
        article_outline: Builds an article's outline.
        resolve_library_id: Finds libraries by name.
        query_docs: Answers ``query-docs``.
        list_modes: Lists the modes the instance can run, for the ``mode`` argument.
        caller: Names the account of the current request.
        app: The MCP Apps configuration of ``view_search``: the UI resource that renders it.
    """
    mcp.add_middleware(ModesOnOffer(list_modes=list_modes))

    register_search_tools(mcp, search_docs_text=search_docs_text, caller=caller, app=app)

    @mcp.tool(
        name="search_all_docs",
        annotations=ToolAnnotations(title="Search all libraries", **TOOL_HINTS),
    )
    async def search_all_docs_tool(
        query: Annotated[
            str,
            Field(
                min_length=1,
                max_length=MAX_QUERY,
                description=(
                    "Identifier, error message or question; words in double quotes match only "
                    "that exact phrase"
                ),
            ),
        ],
        library: Annotated[
            str | None,
            Field(
                max_length=MAX_NAME,
                description=f"Only this library's results; else all. {LIBRARY_ARGUMENT}",
            ),
        ] = None,
        tags: Annotated[
            list[Tag] | None,
            Field(max_length=MAX_TAGS, description="Only articles with these tags"),
        ] = None,
        tags_match: Annotated[TagMatch, Field(description="'any' or 'all' of tags")] = TagMatch.ANY,
        limit: SearchLimit = 10,
        path_prefix: PathPrefix = "",
    ) -> SearchAllToolResult:
        """Search every library at once when you do not know which one documents something.

        Only each library's default version is searched; each result names its library and
        version, and `libraries` counts the matches of the libraries with the most (`path_prefix`
        aside; `more_libraries` says how many more match). The results come grouped by library
        and article, the best first (`group` is its rank).
        Narrow with `library` (an ID or a name), or use `search_docs` with a `ref` for another
        version. Chunk IDs work with `read_chunk`. Words in double quotes ("too large") match
        only that exact phrase.

        Args:
            query: Identifier, error message or question.
            library: Library ID or name: only its results; else all.
            tags: Only articles with these tags.
            tags_match: 'any' or 'all' of tags.
            limit: How many results to return, best first.
            path_prefix: Only articles inside this directory of their library.

        Returns:
            The results across libraries, grouped by library and article, with the matches per
            library.
        """
        found = await search_all_libraries(
            SearchAllQuery(
                query=query,
                library=library,
                tags=tags or [],
                tags_match=tags_match,
                limit=limit,
                path_prefix=path_prefix,
            )
        )
        return SearchAllToolResult.leading(found)

    register_reading_tools(mcp, read_chunk=read_chunk, article_outline=article_outline)
    register_context7_tools(
        mcp, resolve_library_id=resolve_library_id, query_docs=query_docs, caller=caller
    )
