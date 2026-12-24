"""The routes that search, read a chunk and answer like context7, behind one router."""

from collections.abc import Awaitable, Callable
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query
from fastapi.exceptions import RequestValidationError
from pydantic import ValidationError

from exactdocs.retrieval.adapters.driving.http._answers import build_answer_router
from exactdocs.retrieval.adapters.driving.http._context7 import context7_routes
from exactdocs.retrieval.adapters.driving.http._outline import outline_router
from exactdocs.retrieval.constants import (
    MAX_CHOSEN_LIBRARIES,
    MAX_QUERY,
    MAX_TAG,
    MAX_TAGS,
)
from exactdocs.retrieval.dtos import (
    ChunkOut,
    ReadChunkQuery,
    RequestedMode,
    RequestedSearchAllMode,
    SearchAllQuery,
    SearchAllResult,
    SearchDocsQuery,
    SearchDocsResult,
)
from exactdocs.retrieval.models import (
    ResultGrouping,
    TagMatch,
)
from exactdocs.retrieval.ports.driving import (
    AnswerQuestion,
    ArticleOutline,
    GetAnswerAvailability,
    QueryDocs,
    ReadChunk,
    ResolveLibraryId,
    SearchAllLibraries,
    SearchDocs,
)
from exactdocs_kernel import MAX_NAME


def build_router(
    *,
    search_docs: SearchDocs,
    search_all_libraries: SearchAllLibraries,
    read_chunk: ReadChunk,
    article_outline: ArticleOutline,
    resolve_library_id: ResolveLibraryId,
    query_docs: QueryDocs,
    answer_question: AnswerQuestion,
    get_answer_availability: GetAnswerAvailability,
    caller: Callable[..., Awaitable[str | None]],
) -> APIRouter:
    """Expose retrieval: search beside the catalog's ``/libraries`` routes, ``/chunks``, ``/c7``.

    ``caller`` is a FastAPI dependency naming the account of the request: its LLM searches are
    rate limited and its spend counted to it.

    Args:
        search_docs: Searches one version.
        search_all_libraries: Searches the default version of every library.
        read_chunk: Reads one chunk.
        article_outline: Builds an article's outline.
        resolve_library_id: Finds libraries by name.
        query_docs: Answers ``query-docs``.
        answer_question: Runs the answering agent (``/answer``).
        get_answer_availability: Says whether it can run.
        caller: The dependency naming the request's account.

    Returns:
        The router.
    """
    router = APIRouter(tags=["retrieval"])
    account = Annotated[str | None, Depends(caller)]
    router.include_router(outline_router(article_outline))
    router.include_router(
        build_answer_router(
            answer_question=answer_question,
            get_answer_availability=get_answer_availability,
            caller=caller,
        )
    )

    # The ref is `?ref=` (it may contain `/`); no ref means the default version.
    @router.get("/libraries/{owner}/{repo}/search")
    async def search(
        owner: str,
        repo: str,
        searcher: account,
        q: Annotated[
            str,
            Query(
                min_length=1,
                max_length=MAX_QUERY,
                description=(
                    "Identifier, error or question. Words in double quotes match only that "
                    "exact phrase."
                ),
            ),
        ],
        ref: Annotated[str | None, Query(max_length=MAX_NAME)] = None,
        tags: Annotated[
            list[Annotated[str, Query(max_length=MAX_TAG)]] | None,
            Query(max_length=MAX_TAGS, description="Repeat or comma-separate."),
        ] = None,
        tags_match: TagMatch = TagMatch.ANY,
        limit: Annotated[int | None, Query(ge=1, le=50)] = None,
        mode: Annotated[
            RequestedMode | None,
            Query(
                max_length=MAX_NAME,
                description=(
                    "The retrieval mode, if available (422 "
                    "`mode_unavailable` otherwise) and allowed for your account (403 "
                    "`mode_not_allowed` otherwise). Default: your account's own mode, else the "
                    "library's, else the instance's, else the best one configured."
                ),
            ),
        ] = None,
        group_by: Annotated[
            ResultGrouping,
            Query(
                description=(
                    "`chunk` (default here): the results best first. `article`: the same results "
                    "grouped by article, as MCP's `search_docs` returns them (each result's "
                    "`group`)."
                )
            ),
        ] = ResultGrouping.CHUNK,
    ) -> SearchDocsResult:
        """Search one exact version; never another one.

        `retrieval` says how the search ran: the mode that answered, who chose it, the steps
        with their models, and why a cheaper mode answered than the one chosen.

        Args:
            owner: The library's owner.
            repo: The library's repository name.
            q: The query.
            ref: The exact version; the default version without one.
            tags: Only chunks of articles so tagged.
            tags_match: `any` or `all` of the tags.
            limit: How many results at most; without one, 3 when a reranker reordered them,
                else 5.
            mode: The retrieval mode; the default without one.
            group_by: `chunk` (best first) or `article` (grouped by article).
            searcher: The account searching.

        Returns:
            The results of that version.

        Raises:
            RequestValidationError: The query does not validate (a 422, like the request's own).
        """
        try:
            query = SearchDocsQuery(
                library=f"/{owner}/{repo}",
                ref=ref,
                query=q,
                tags=tags or [],
                tags_match=tags_match,
                limit=limit,
                mode=mode,
                group_by=group_by,
            )
        except ValidationError as error:  # what the Query() bounds above cannot see
            raise RequestValidationError(error.errors()) from error
        return await search_docs(query, caller=searcher)

    @router.get("/search")
    async def search_all(
        searcher: account,
        q: Annotated[
            str,
            Query(
                min_length=1,
                max_length=MAX_QUERY,
                description=(
                    "Identifier, error or question. Words in double quotes match only that "
                    "exact phrase."
                ),
            ),
        ],
        library: Annotated[
            list[Annotated[str, Query(max_length=MAX_NAME)]] | None,
            Query(
                max_length=MAX_CHOSEN_LIBRARIES,
                description=(
                    "`/owner/repo` of a library to search; repeat or comma-separate for "
                    "several. None: every library you may read."
                ),
            ),
        ] = None,
        tags: Annotated[
            list[Annotated[str, Query(max_length=MAX_TAG)]] | None,
            Query(max_length=MAX_TAGS, description="Repeat or comma-separate."),
        ] = None,
        tags_match: TagMatch = TagMatch.ANY,
        limit: Annotated[int, Query(ge=1, le=50)] = 10,
        mode: Annotated[
            RequestedSearchAllMode | None,
            Query(
                description=(
                    "The mode, if it can run (422 `mode_unavailable`) and you may use it (403 "
                    "`mode_not_allowed`). Default: your account's mode if it can run, else BM25."
                ),
            ),
        ] = None,
        group_by: Annotated[
            ResultGrouping,
            Query(
                description=(
                    "`chunk` (default here): the results best first. `article`: the same results "
                    "grouped by library and article, as MCP's `search_all_docs` returns them."
                )
            ),
        ] = ResultGrouping.CHUNK,
    ) -> SearchAllResult:
        """Search the default version of every library, or of the chosen ones, in one ranking.

        `libraries` counts the BM25 matches per library. Each result carries its `bm25_rank` and
        `vector_rank`; `retrieval` says which mode answered, with which steps and models, and
        why BM25 answered a vector search.

        Args:
            q: The query.
            library: Only these libraries' results.
            tags: Only chunks of articles so tagged.
            tags_match: `any` or `all` of the tags.
            limit: How many results at most.
            mode: The retrieval mode; `bm25` without one.
            group_by: `chunk` (best first) or `article` (grouped by library and article).
            searcher: The account searching.

        Returns:
            The results across libraries.

        Raises:
            RequestValidationError: The query does not validate.
        """
        try:
            query = SearchAllQuery(
                query=q,
                libraries=library or [],
                tags=tags or [],
                tags_match=tags_match,
                limit=limit,
                mode=mode,
                group_by=group_by,
            )
        except ValidationError as error:
            raise RequestValidationError(error.errors()) from error
        return await search_all_libraries(query, caller=searcher)

    @router.get("/chunks/{chunk_id}")
    async def get_chunk(chunk_id: Annotated[str, Path(max_length=MAX_NAME)]) -> ChunkOut:
        """Read a chunk verbatim by the ID of a search result.

        404 `not_found` when no version serves the ID; 409 `stale_chunk` when its version was
        re-synced since: search the version again for current IDs.

        Args:
            chunk_id: The chunk's ID.

        Returns:
            The chunk.
        """
        return await read_chunk(ReadChunkQuery(chunk_id=chunk_id))

    context7_routes(router, resolve_library_id, query_docs, caller)

    return router
