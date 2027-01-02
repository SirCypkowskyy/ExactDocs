"""The router of libraries, their versions and their jobs, put together."""

from collections.abc import Awaitable, Callable

from fastapi import APIRouter, Request

from exactdocs.ingestion.adapters.driving.http._jobs import cancel_router, read_router
from exactdocs.ingestion.adapters.driving.http._libraries import add_library_routes, add_sync_route
from exactdocs.ingestion.adapters.driving.http._removals import removal_router
from exactdocs.ingestion.adapters.driving.http._repositories import add_repository_routes
from exactdocs.ingestion.adapters.driving.http._senders import CredentialSenders
from exactdocs.ingestion.adapters.driving.http._settings import manual_tags_router, settings_router
from exactdocs.ingestion.adapters.driving.http._sources import sources_router
from exactdocs.ingestion.ports.driving import (
    AddLibrary,
    AddVersion,
    ApplySources,
    CancelJob,
    CheckRepository,
    GetJob,
    GetLibraryAccess,
    ListJobs,
    ListLatestJobs,
    ListLibraryJobs,
    ListRepositoryRefs,
    PlanSources,
    PreviewRepository,
    ReimportVersion,
    RemoveLibrary,
    RemoveVersion,
    ReplaceCredential,
    SyncLibrary,
    TagArticle,
    UpdateLibrarySettings,
)


def build_router(
    *,
    get_job: GetJob,
    get_library_access: GetLibraryAccess,
    list_latest_jobs: ListLatestJobs,
    list_jobs: ListJobs,
    list_library_jobs: ListLibraryJobs,
    check_repository: CheckRepository,
    list_repository_refs: ListRepositoryRefs,
    preview_repository: PreviewRepository,
    add_library: AddLibrary,
    add_version: AddVersion,
    remove_version: RemoveVersion,
    remove_library: RemoveLibrary,
    sync_library: SyncLibrary,
    reimport_version: ReimportVersion,
    replace_credential: ReplaceCredential,
    tag_article: TagArticle,
    update_library_settings: UpdateLibrarySettings,
    plan_sources: PlanSources,
    apply_sources: ApplySources,
    require_session: Callable[[Request], Awaitable[object]],
    require_admin_session: Callable[[Request], Awaitable[object]],
    require_operator: Callable[..., Awaitable[object]],
    cancel_job: CancelJob,
    caller_name: Callable[..., Awaitable[str | None]],
) -> APIRouter:
    """Expose adding a library, the repository checks and the job read side.

    ``require_session`` refuses (401) a request that is not signed in with a session cookie. A
    request that carries a ``credential`` needs one: an API token (an MCP client's, say) may
    read and add public docs, but must not set or replace what is used to read a private repo.

    Args:
        get_job: Reads one job.
        get_library_access: Says whether a library has a stored credential.
        list_latest_jobs: Lists the newest job of every (library, version).
        list_jobs: Lists a page of the jobs of every readable library.
        list_library_jobs: Lists a page of a library's jobs.
        check_repository: Validates a git URL.
        list_repository_refs: Lists a repository's branches and tags.
        preview_repository: Lists the files an import would take.
        add_library: Creates a library and queues its import.
        add_version: Pins another ref of a library and queues its import.
        remove_version: Removes a version.
        remove_library: Removes a library.
        sync_library: Re-syncs a library's branch versions.
        reimport_version: Re-imports a tag version that moved upstream.
        replace_credential: Reads a library's repository with another credential.
        tag_article: Sets an article path's manual tags.
        update_library_settings: Replaces a library's settings.
        plan_sources: Compares a sources file with the instance.
        apply_sources: Applies a sources file.
        require_session: Refuses (401) a request without a session cookie.
        require_admin_session: Refuses also (403) an account that is not an instance admin: only
            admins use the GitHub App.
        require_operator: Refuses (403) a caller that is not an operator; a session or an
            API token may call (the CLI and CI only have tokens).
        cancel_job: Cancels a queued or running job.
        caller_name: A FastAPI dependency naming the caller (a user name), recorded as who
            cancelled a job.

    Returns:
        The router, with the job, removal, manual-tag, settings and sources routes included.
    """
    router = APIRouter(tags=["ingestion"])
    router.include_router(manual_tags_router(tag_article))
    router.include_router(settings_router(update_library_settings))
    router.include_router(
        sources_router(
            plan_sources=plan_sources,
            apply_sources=apply_sources,
            require_operator=require_operator,
        )
    )
    senders = CredentialSenders(
        require_session=require_session, require_admin_session=require_admin_session
    )
    add_repository_routes(
        router,
        check_repository=check_repository,
        list_repository_refs=list_repository_refs,
        preview_repository=preview_repository,
        senders=senders,
    )
    add_library_routes(
        router,
        add_library=add_library,
        add_version=add_version,
        reimport_version=reimport_version,
        replace_credential=replace_credential,
        senders=senders,
    )
    router.include_router(removal_router(remove_version, remove_library))
    add_sync_route(router, sync_library=sync_library)
    router.include_router(
        read_router(get_job, list_latest_jobs, list_jobs, list_library_jobs, get_library_access)
    )
    router.include_router(cancel_router(cancel_job, caller_name))

    return router
