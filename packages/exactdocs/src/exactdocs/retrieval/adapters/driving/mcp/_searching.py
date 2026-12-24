"""The tools that search one library version."""

from collections.abc import Callable
from typing import Annotated

from fastmcp import FastMCP
from fastmcp.apps.config import AppConfig
from fastmcp.tools import ToolResult
from fastmcp.utilities.json_schema import compress_schema
from mcp.types import TextContent, ToolAnnotations
from pydantic import Field

from exactdocs.retrieval.adapters.driving.mcp._app import search_app, search_ui
from exactdocs.retrieval.adapters.driving.mcp._arguments import (
    LibraryArgument,
    PathPrefix,
    SearchLimit,
)
from exactdocs.retrieval.adapters.driving.mcp._modes import mode_description
from exactdocs.retrieval.adapters.driving.mcp._text import format_search
from exactdocs.retrieval.constants._queries import (
    MAX_QUERY,
    MAX_TAGS,
    VIEW_SEARCH_DESCRIPTION,
    WHOLE_FIRST_CHUNK_TOKEN_CAP,
)
from exactdocs.retrieval.dtos import (
    RequestedMode,
    SearchDocsQuery,
    SearchDocsResult,
    Tag,
)
from exactdocs.retrieval.kinds import Detail
from exactdocs.retrieval.models import (
    RetrievalMode,
    TagMatch,
    default_token_budget,
)
from exactdocs.retrieval.ports.driving import (
    SearchDocsText,
)
from exactdocs_kernel import MAX_NAME, NOTICE, TOOL_HINTS


def register_search_tools(
    mcp: FastMCP,
    *,
    search_docs_text: SearchDocsText,
    caller: Callable[[], str | None],
    app: AppConfig,
) -> None:
    """Register ``search_docs`` and ``view_search``, which search one library version.

    Args:
        mcp: The server to register the tools on.
        search_docs_text: Searches one version, with the chunks for the text.
        caller: Names the account of the current request.
        app: The MCP Apps configuration of ``view_search``: the UI resource that renders it.
    """

    @mcp.tool(
        name="search_docs",
        annotations=ToolAnnotations(title="Search a library version", **TOOL_HINTS),
        # The schema FastMCP derives from a return annotation: the text is not the JSON (#748).
        output_schema=compress_schema(
            SearchDocsResult.model_json_schema(mode="serialization"), prune_titles=True
        ),
    )
    async def search_docs_tool(
        library: LibraryArgument,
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
        ref: Annotated[
            str | None,
            Field(
                max_length=MAX_NAME,
                description="Exact imported ref, e.g. 'v19.1'; default version if empty",
            ),
        ] = None,
        tags: Annotated[
            list[Tag] | None,
            Field(max_length=MAX_TAGS, description="Only articles with these tags"),
        ] = None,
        tags_match: Annotated[TagMatch, Field(description="'any' or 'all' of tags")] = TagMatch.ANY,
        limit: SearchLimit | None = None,
        path_prefix: PathPrefix = "",
        mode: Annotated[
            RequestedMode | None,
            Field(description=mode_description([RetrievalMode.BM25])),  # see ModesOnOffer
        ] = None,
        detail: Annotated[
            Detail,
            Field(
                description=(
                    f"'concise': the best sections whole up to about "
                    f"{default_token_budget(reranked=True):,} tokens after a reranker, "
                    f"{default_token_budget(reranked=False):,} without; 'detailed': up to "
                    f"{WHOLE_FIRST_CHUNK_TOKEN_CAP:,}"
                )
            ),
        ] = Detail.CONCISE,
    ) -> ToolResult:
        """Search one library version. Returns the best sections whole, verbatim, best first.

        The text holds the results best first, each section's chunk whole while they fit about
        1,000 tokens after a reranker and 3,000 without (`detail` 'detailed': 10,000); the rest
        are listed with their chunk IDs for `read_chunk`. The structured content has every
        result's location, source link and snippet, grouped by article (`group` is the article's
        rank). An empty result with `coverage.complete` true means this version has no match.
        It never falls back to another version; pass `ref` to pin one (a ref that misses or adds
        only a leading `v` is read as that version, noted). `path_prefix` keeps the articles of
        one directory, as `list_articles` does. An empty optional argument counts as not given;
        a library name is resolved to its ID; a `limit` out of range is clamped. Without a
        `limit` it returns 3 results when a reranker reordered them, else 5.
        Words in double quotes ("too large") match only that exact phrase, in every mode; the
        other words match if any of them is there.

        Args:
            library: Library ID, e.g. '/facebook/react', or its name.
            query: Identifier, error message or question.
            ref: Exact imported ref; the default version if empty.
            tags: Only articles with these tags.
            tags_match: 'any' or 'all' of tags.
            limit: How many results to return, best first; if empty, 3 after a reranker, else 5.
            path_prefix: Only articles inside this directory.
            mode: Retrieval mode; the default if empty.
            detail: How much chunk text the results carry.

        Returns:
            The notice and the results as compact text, with the results as structured content.
        """
        searched = await search_docs_text(
            SearchDocsQuery(
                library=library,
                ref=ref,
                query=query,
                tags=tags or [],
                tags_match=tags_match,
                limit=limit,
                mode=mode,
                path_prefix=path_prefix,
            ),
            detail=detail,
            caller=caller(),
        )
        return ToolResult(
            content=[
                TextContent(type="text", text=NOTICE),
                TextContent(type="text", text=format_search(searched)),
            ],
            structured_content=searched.found.model_dump(mode="json"),
        )

    @mcp.tool(
        name="view_search",
        app=app,
        annotations=ToolAnnotations(title="Show search results", **TOOL_HINTS),
        description=VIEW_SEARCH_DESCRIPTION,
        output_schema=None,
    )
    async def view_search_tool(
        library: LibraryArgument,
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
        ref: Annotated[
            str | None,
            Field(
                max_length=MAX_NAME,
                description="Exact imported ref, e.g. 'v19.1'; default version if empty",
            ),
        ] = None,
        tags: Annotated[
            list[Tag] | None,
            Field(max_length=MAX_TAGS, description="Only articles with these tags"),
        ] = None,
        tags_match: Annotated[TagMatch, Field(description="'any' or 'all' of tags")] = TagMatch.ANY,
        limit: SearchLimit | None = None,
        path_prefix: PathPrefix = "",
    ) -> ToolResult:
        """Search one library version and show the results as UI (the description is the tool's).

        Args:
            library: Library ID, e.g. '/facebook/react', or its name.
            query: Identifier, error message or question.
            ref: Exact imported ref; the default version if empty.
            tags: Only articles with these tags.
            tags_match: 'any' or 'all' of tags.
            limit: How many results to return, best first; if empty, 3 after a reranker, else 5.
            path_prefix: Only articles inside this directory.

        Returns:
            The notice and the results as text, with the notice and the UI as structured content.
        """
        searched = await search_docs_text(
            SearchDocsQuery(
                library=library,
                ref=ref,
                query=query,
                tags=tags or [],
                tags_match=tags_match,
                limit=limit,
                path_prefix=path_prefix,
            ),
            caller=caller(),
        )
        found = searched.found
        structured = search_ui(search_app(query, found))
        if found.notes:  # how the ref was read (#605); the server adds them to the text too
            structured["notes"] = list(found.notes)
        return ToolResult(
            content=[
                TextContent(type="text", text=NOTICE),
                TextContent(type="text", text=format_search(searched)),
            ],
            structured_content=structured,
        )
