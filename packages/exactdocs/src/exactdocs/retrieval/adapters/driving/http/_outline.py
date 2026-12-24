"""An article's outline: its headings with their chunk IDs."""

from typing import Annotated

from fastapi import APIRouter, Query
from fastapi.exceptions import RequestValidationError
from pydantic import ValidationError

from exactdocs.retrieval.dtos import (
    ArticleOutlineOut,
    ArticleOutlineQuery,
)
from exactdocs.retrieval.ports.driving import (
    ArticleOutline,
)
from exactdocs_kernel import MAX_NAME, MAX_PATH


def outline_router(article_outline: ArticleOutline) -> APIRouter:
    """Expose ``GET /libraries/{owner}/{repo}/outline``, beside the catalog's article route.

    Args:
        article_outline: The driving port that builds the outline.

    Returns:
        A router with the one route.
    """
    router = APIRouter(tags=["retrieval"])

    @router.get("/libraries/{owner}/{repo}/outline")
    async def outline(
        owner: str,
        repo: str,
        path: Annotated[str, Query(min_length=1, max_length=MAX_PATH)],
        ref: Annotated[str | None, Query(max_length=MAX_NAME)] = None,
    ) -> ArticleOutlineOut:
        """An article's heading tree with a chunk ID per heading, without its text.

        404 `not_found` for a version that is not imported or a path it does not have.

        Args:
            owner: Repository owner, the first part of the library ID.
            repo: Repository name, the second part of the library ID.
            path: Article path in that version.
            ref: Exact imported ref; the default version when absent.

        Returns:
            The outline and the version that answered.

        Raises:
            RequestValidationError: The library ID or path does not validate (a 422).
        """
        try:
            query = ArticleOutlineQuery(library=f"/{owner}/{repo}", ref=ref, path=path)
        except ValidationError as error:  # what the Query() bounds above cannot see
            raise RequestValidationError(error.errors()) from error
        return await article_outline(query)

    return router
