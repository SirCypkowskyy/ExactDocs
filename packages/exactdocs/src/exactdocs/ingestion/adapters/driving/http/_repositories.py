"""Routes that look at a repository before it is added."""

from collections.abc import Awaitable, Callable
from typing import Annotated

from fastapi import APIRouter, Query, Request, status

from exactdocs.ingestion.dtos import (
    CheckedRepository,
    CheckRepositoryCommand,
    ListRepositoryRefsQuery,
    PreviewRepositoryCommand,
    RepositoryPreview,
    RepositoryRefs,
)
from exactdocs.ingestion.ports.driving import CheckRepository, ListRepositoryRefs, PreviewRepository


async def session_for(
    require_session: Callable[[Request], Awaitable[object]], credential: object, request: Request
) -> None:
    """Demand a signed-in session when the request carries a credential.

    Args:
        require_session: Refuses (401) a request without a session cookie.
        credential: The credential the request carries, if any.
        request: The HTTP request.
    """
    if credential is not None:
        await require_session(request)


def add_repository_routes(
    router: APIRouter,
    *,
    check_repository: CheckRepository,
    list_repository_refs: ListRepositoryRefs,
    preview_repository: PreviewRepository,
    require_session: Callable[[Request], Awaitable[object]],
) -> None:
    """Add the checks, the refs and the preview of a repository.

    Args:
        router: The router the routes are added to.
        check_repository: Validates a git URL.
        list_repository_refs: Lists a repository's branches and tags.
        preview_repository: Lists the files an import would take.
        require_session: Refuses (401) a request without a session cookie.
    """

    @router.post("/repositories/check")
    async def check(command: CheckRepositoryCommand, request: Request) -> CheckedRepository:
        """Check a git URL (nothing is saved); the URL is never echoed back.

        A `credential` needs a signed-in session, not an API token.

        Args:
            command: The URL and, optionally, the library ID and credential.
            request: The HTTP request, for the caller's session.

        Returns:
            What a new library from the repository would look like.
        """
        await session_for(require_session, command.credential, request)
        return await check_repository(command)

    @router.get("/repositories/refs")
    async def list_refs(
        url: Annotated[str, Query(min_length=1, max_length=2048)],
    ) -> RepositoryRefs:
        """List the tags and branches of a public repository (the URL is never echoed back).

        A private repository uses `POST /repositories/refs`: a credential never goes in a URL.

        Args:
            url: The repository URL.

        Returns:
            The repository's refs.
        """
        return await list_repository_refs(ListRepositoryRefsQuery(url=url))

    @router.post("/repositories/refs")
    async def list_refs_with_credential(
        query: ListRepositoryRefsQuery, request: Request
    ) -> RepositoryRefs:
        """List the tags and branches of a repository, private ones with a `credential`.

        The same answer as `GET /repositories/refs`; the body keeps the credential out of URLs
        and logs, and nothing is stored. A `credential` needs a signed-in session, not an API
        token.

        Args:
            query: The repository URL and, for a private one, the credential.
            request: The HTTP request, for the caller's session.

        Returns:
            The repository's refs.
        """
        await session_for(require_session, query.credential, request)
        return await list_repository_refs(query)

    @router.post(
        "/repositories/preview",
        responses={
            # The envelope schema lives in bootstrap (every /api/v1 route documents it): only
            # its name is referenced here, the domain does not import bootstrap.
            status.HTTP_429_TOO_MANY_REQUESTS: {
                "content": {
                    "application/json": {"schema": {"$ref": "#/components/schemas/ErrorResponse"}}
                },
                "description": "Every preview slot is taken (`preview_busy`); try again shortly.",
                "headers": {
                    "Retry-After": {
                        "description": "Seconds to wait before trying again.",
                        "schema": {"type": "integer"},
                    }
                },
            }
        },
    )
    async def preview(command: PreviewRepositoryCommand, request: Request) -> RepositoryPreview:
        """List the articles an import of this URL, ref and patterns would take (a dry run).

        Only the commit's tree is fetched, plus the root `context7.json` alone (no other file
        content), and nothing is stored. Without paths, the file's folders and exclusions are
        applied (see `include_paths`, `exclude_paths`, `context7`). `files` lists the first
        matching paths; `total` counts all matches and `truncated` says they were cut. Paths are
        untrusted text. A `credential` needs a signed-in session, not an API token.

        Args:
            command: The URL, the ref and the paths.
            request: The HTTP request, for the caller's session.

        Returns:
            The files the import would take.
        """
        await session_for(require_session, command.credential, request)
        return await preview_repository(command)
