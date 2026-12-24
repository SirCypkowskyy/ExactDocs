"""Routes of a library's settings and of the tags set by hand."""

from typing import Annotated

from fastapi import APIRouter, Query, Request, Response, status

from exactdocs.ingestion.dtos import (
    LibrarySettingsIn,
    ManualTagsIn,
    TagArticleCommand,
    TaggedArticle,
    UpdatedLibrarySettings,
    UpdateLibrarySettingsCommand,
)
from exactdocs.ingestion.ports.driving import TagArticle, UpdateLibrarySettings
from exactdocs_kernel import MAX_PATH

_ArticlePath = Annotated[
    str,
    Query(
        min_length=1,
        max_length=MAX_PATH,
        description="An article path, as in any version; the articles renamed from it follow.",
    ),
]


def manual_tags_router(tag_article: TagArticle) -> APIRouter:
    """Build the routes that set and remove the tags users give an article path by hand.

    Args:
        tag_article: Sets an article path's manual tags.

    Returns:
        The router.
    """
    router = APIRouter(tags=["ingestion"])

    # Next to the catalog's `GET .../tags` (a version's tag counts): these write the library's.
    @router.put("/libraries/{owner}/{repo}/tags", name="set_manual_tags")
    async def set_path_tags(
        owner: str, repo: str, path: _ArticlePath, body: ManualTagsIn
    ) -> TaggedArticle:
        """Tag an article path by hand, for every version of the library.

        The tags replace the path's manual tags and combine with the imported ones (front matter,
        path rules) of the article at `path` in every version, and of the article git saw it
        renamed to in later versions. Listings, tag counts and search see them on return; nothing
        is imported or chunked again.

        Args:
            owner: The library ID's owner.
            repo: The library ID's repository name.
            path: The article's path.
            body: The new manual tags.

        Returns:
            The path with its manual tags now.
        """
        return await tag_article(
            TagArticleCommand(library=f"/{owner}/{repo}", path=path, tags=body.tags)
        )

    @router.delete(
        "/libraries/{owner}/{repo}/tags",
        name="remove_manual_tags",
        status_code=status.HTTP_204_NO_CONTENT,
    )
    async def remove_path_tags(owner: str, repo: str, path: _ArticlePath) -> None:
        """Remove every manual tag of an article path; the imported tags stay.

        Args:
            owner: The library ID's owner.
            repo: The library ID's repository name.
            path: The article's path.
        """
        await tag_article(TagArticleCommand(library=f"/{owner}/{repo}", path=path, tags=[]))

    return router


def settings_router(update_library_settings: UpdateLibrarySettings) -> APIRouter:
    """Build the route that edits a library's paths, tag rules and chunking.

    Args:
        update_library_settings: Replaces a library's settings.

    Returns:
        The router.
    """
    router = APIRouter(tags=["ingestion"])

    @router.put(
        "/libraries/{owner}/{repo}/settings",
        name="update_library_settings",
        responses={
            status.HTTP_200_OK: {
                "description": "Nothing changed and nothing failed: nothing is re-processed."
            },
            status.HTTP_202_ACCEPTED: {
                "description": "Stored; a job re-processes every version.",
                "headers": {
                    "Location": {
                        "description": "The job: `/api/v1/jobs/{job_id}`.",
                        "schema": {"type": "string"},
                    }
                },
            },
        },
    )
    async def update_settings(
        owner: str, repo: str, body: LibrarySettingsIn, request: Request, response: Response
    ) -> UpdatedLibrarySettings:
        """Replace the library's paths, tag rules and chunking; every version is then re-processed.

        Send the whole set of paths and tag rules (`GET /libraries/{owner}/{repo}` has the current
        `settings`): what is left out is cleared. `chunking` left out (or null) keeps the stored
        one. Changed paths queue a `reprocess`
        job that fetches every version again at the commit it serves (a branch is not synced)
        and re-imports it; a changed chunking queues a `rechunk` job that cuts the stored
        articles again (and re-tags them), fetching nothing unless a version was stored by an
        older parser (that one is re-imported); only tag rules changed queue a `retag` job that
        re-tags the stored articles, fetching nothing. Each
        version keeps serving its old state until its new one is complete, then switches at
        once (after a `retag`, search's tag filters follow the listings a moment later); one
        that fails keeps the old state and the job fails naming it. Sending the same settings
        again re-runs that failed job. Answers 202 with the job in `Location`, or 200 with no
        job when the settings are unchanged and the last re-processing did not fail (or there
        is no version yet: imports to come use them). 422 for an invalid pattern, tag or chunking
        setting (nothing is stored), 404 for an unknown library.

        Args:
            owner: The library ID's owner.
            repo: The library ID's repository name.
            body: The whole set of paths and tag rules, and the chunking.
            request: The HTTP request, for the job's URL.
            response: The HTTP response, for the status and the `Location` header.

        Returns:
            The settings as stored and the job, if one was queued.
        """
        updated = await update_library_settings(
            UpdateLibrarySettingsCommand(
                library=f"/{owner}/{repo}",
                include_paths=body.include_paths,
                exclude_paths=body.exclude_paths,
                tag_rules=body.tag_rules,
                chunking=body.chunking,
            )
        )
        if updated.job_id is not None:
            response.status_code = status.HTTP_202_ACCEPTED
            response.headers["Location"] = request.url_for("get_job", job_id=updated.job_id).path
        return updated

    return router
