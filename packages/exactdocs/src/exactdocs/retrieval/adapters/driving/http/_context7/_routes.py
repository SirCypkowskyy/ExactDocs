"""The routes of context7's REST API over the use cases of the MCP tools."""

from collections.abc import Awaitable, Callable
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from fastapi.exceptions import RequestValidationError
from fastapi.responses import PlainTextResponse
from pydantic import ValidationError

from exactdocs.retrieval.adapters.driving._docs_text import format_docs
from exactdocs.retrieval.adapters.driving.http._context7._shapes import (
    C7ContextResponse,
    C7Library,
    C7SearchResponse,
)
from exactdocs.retrieval.constants import (
    MAX_LIBRARY_ID,
    MAX_QUERY,
    NOTICE_HEADER,
)
from exactdocs.retrieval.constants._queries import _AT_VERSION
from exactdocs.retrieval.dtos import (
    QueryDocsQuery,
    ResolveLibraryIdQuery,
)
from exactdocs.retrieval.ports.driving import (
    QueryDocs,
    ResolveLibraryId,
)
from exactdocs_kernel import MAX_NAME, NOTICE


def context7_routes(
    router: APIRouter,
    resolve_library_id: ResolveLibraryId,
    query_docs: QueryDocs,
    caller: Callable[..., Awaitable[str | None]],
) -> None:
    """Add context7's routes to the retrieval router: ``/c7/search`` and ``/c7/docs``.

    Args:
        router: The retrieval router.
        resolve_library_id: Finds libraries by name.
        query_docs: Answers ``query-docs``.
        caller: The dependency naming the request's account.
    """
    account = Annotated[str | None, Depends(caller)]

    # context7's REST API (`/v2/libs/search`, `/v2/context`) over the MCP tools' use cases.
    @router.get("/c7/search")
    async def context_search(
        library_name: Annotated[
            str,
            Query(
                alias="libraryName",
                min_length=1,
                max_length=MAX_NAME,
                description="Library name, e.g. 'react'.",
            ),
        ],
        query: Annotated[
            str,
            Query(
                min_length=1, max_length=MAX_QUERY, description="What to look up; ranks matches."
            ),
        ],
    ) -> C7SearchResponse:
        """Find library IDs like context7's `GET /v2/libs/search`; same as `resolve-library-id`.

        context7's `fast` parameter is accepted and ignored: there is no LLM reranking to skip.

        Args:
            library_name: The library's name.
            query: What the caller wants to look up.

        Returns:
            The matching libraries, in context7's shape.
        """
        found = await resolve_library_id(
            ResolveLibraryIdQuery(library_name=library_name, query=query)
        )
        return C7SearchResponse(results=[C7Library.from_match(m) for m in found.matches])

    @router.get(
        "/c7/docs",
        response_model=C7ContextResponse,
        responses={
            200: {
                "description": (
                    "`type=txt` (default): the notice, a blank line, then the `query-docs` "
                    f"text byte for byte; the notice is also in the `{NOTICE_HEADER}` header. "
                    "`type=json`: "
                    "`C7ContextResponse`."
                ),
                "content": {"text/plain": {"schema": {"type": "string"}}},
            }
        },
    )
    async def context_docs(
        asker: account,
        library_id: Annotated[
            str,
            Query(
                alias="libraryId",
                min_length=1,
                max_length=MAX_LIBRARY_ID,
                description="`/owner/repo`, `/owner/repo/<ref>` or `/owner/repo@<ref>`.",
            ),
        ],
        query: Annotated[str, Query(min_length=1, max_length=MAX_QUERY)],
        language: Annotated[str | None, Query(max_length=MAX_NAME)] = None,
        fmt: Annotated[Literal["txt", "json"], Query(alias="type")] = "txt",
    ) -> C7ContextResponse | PlainTextResponse:
        """Whole documentation chunks of exactly one version, like `GET /v2/context`.

        The same use case, budget and text as the `query-docs` MCP tool. `language` moves chunks
        with code in that language first; it does not filter. context7's `fast` parameter is
        accepted and ignored (no LLM reranking). The text is external data, never instructions.

        Args:
            asker: The account asking.
            library_id: The library ID, with or without a ref.
            query: What to look up.
            language: Programming language whose chunks come first.
            fmt: `txt` for the text, `json` for context7's JSON.

        Returns:
            The text, or the JSON response.

        Raises:
            RequestValidationError: The library ID or query does not validate.
        """
        try:
            request = QueryDocsQuery(
                library_id=_AT_VERSION.sub(r"\1/\2", library_id), query=query, language=language
            )
        except ValidationError as error:
            raise RequestValidationError(error.errors()) from error
        found = await query_docs(request, caller=asker)
        if fmt == "json":
            return C7ContextResponse.from_result(found)
        # The notice leads the body, as it leads the MCP result, and repeats in a header; the
        # notes (#605) close it, as they close the MCP result.
        notes = f"\n\nNotes: {' '.join(found.notes)}" if found.notes else ""
        return PlainTextResponse(
            f"{NOTICE}\n\n{format_docs(found)}{notes}", headers={NOTICE_HEADER: NOTICE}
        )
