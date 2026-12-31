"""Routes that add a library or a version, and sync a library."""

from fastapi import APIRouter, Request, Response, status

from exactdocs.ingestion.adapters.driving.http._senders import CredentialSenders
from exactdocs.ingestion.dtos import (
    AddedLibrary,
    AddedVersion,
    AddLibraryCommand,
    AddVersionBody,
    AddVersionCommand,
    LibraryAccess,
    ReimportedVersion,
    ReimportVersionBody,
    ReimportVersionCommand,
    ReplaceCredentialBody,
    ReplaceCredentialCommand,
    SyncedLibrary,
    SyncLibraryCommand,
)
from exactdocs.ingestion.models import SyncStatus
from exactdocs.ingestion.ports.driving import (
    AddLibrary,
    AddVersion,
    ReimportVersion,
    ReplaceCredential,
    SyncLibrary,
)


def add_library_routes(
    router: APIRouter,
    *,
    add_library: AddLibrary,
    add_version: AddVersion,
    reimport_version: ReimportVersion,
    replace_credential: ReplaceCredential,
    senders: CredentialSenders,
) -> None:
    """Add the routes that import a library, another version of it, or a moved tag.

    Args:
        router: The router the routes are added to.
        add_library: Creates a library and queues its import.
        add_version: Pins another ref of a library and queues its import.
        reimport_version: Re-imports a tag version that moved upstream.
        replace_credential: Reads a library's repository with another credential.
        senders: Refuses a caller who may not send the credential of a request.
    """

    @router.post(
        "/libraries",
        status_code=status.HTTP_201_CREATED,
        responses={
            status.HTTP_429_TOO_MANY_REQUESTS: {
                "content": {
                    "application/json": {"schema": {"$ref": "#/components/schemas/ErrorResponse"}}
                },
                "description": "Sent without paths while every preview slot is taken, so the "
                "repository's `context7.json` could not be read (`preview_busy`); nothing is "
                "stored. Try again shortly.",
                "headers": {
                    "Retry-After": {
                        "description": "Seconds to wait before trying again.",
                        "schema": {"type": "integer"},
                    }
                },
            }
        },
    )
    async def add(command: AddLibraryCommand, request: Request, response: Response) -> AddedLibrary:
        """Create a library, pin its ref to a commit and queue the import (see the job ID).

        `Location` is the new library. Without paths, those of the repository's `context7.json`
        are taken; if every preview slot stays busy so it cannot be read, the answer is 429
        `preview_busy` and nothing is stored.

        Args:
            command: The repository, the ref, the paths and the settings.
            request: The HTTP request, for the caller's session and the `Location`.
            response: The HTTP response, for the `Location` header.

        Returns:
            The new library and its queued import.
        """
        await senders.check(command.credential, request)
        added = await add_library(command)
        response.headers["Location"] = f"{request.url.path.rstrip('/')}{added.library_id}"
        return added

    @router.post(
        "/libraries/{owner}/{repo}/versions",
        status_code=status.HTTP_202_ACCEPTED,
        responses={
            status.HTTP_202_ACCEPTED: {
                "headers": {
                    "Location": {
                        "description": "The import job: `/api/v1/jobs/{job_id}`.",
                        "schema": {"type": "string"},
                    }
                }
            }
        },
    )
    async def add_another_version(
        owner: str, repo: str, body: AddVersionBody, request: Request, response: Response
    ) -> AddedVersion:
        """Import another version of the library with the library's own settings.

        The import is queued: `Location` is its job. A ref the library already has is a 409.

        Args:
            owner: The library ID's owner.
            repo: The library ID's repository name.
            body: The ref and, optionally, a credential.
            request: The HTTP request, for the caller's session and the job's URL.
            response: The HTTP response, for the `Location` header.

        Returns:
            The pinned version and its queued import.
        """
        await senders.check(body.credential, request)
        added = await add_version(
            AddVersionCommand(
                library=f"/{owner}/{repo}".lower(), ref=body.ref, credential=body.credential
            )
        )
        response.headers["Location"] = request.url_for("get_job", job_id=added.job_id).path
        return added

    @router.put("/libraries/{owner}/{repo}/credential")
    async def replace(
        owner: str, repo: str, body: ReplaceCredentialBody, request: Request
    ) -> LibraryAccess:
        """Read the library's repository with another credential from now on.

        The credential is tried on the repository first: one that cannot read it changes
        nothing. The old one is deleted; versions are kept. For the library's admins signed in
        with a session, not an API token; `github_app` is for instance admins only.

        Args:
            owner: The library ID's owner.
            repo: The library ID's repository name.
            body: The new credential.
            request: The HTTP request, for the caller's session.

        Returns:
            The library's access: private.
        """
        await senders.check(body.credential, request)
        return await replace_credential(
            ReplaceCredentialCommand(library=f"/{owner}/{repo}".lower(), credential=body.credential)
        )

    # Not `/versions/{ref}/reimport`: a ref may hold slashes, so nothing can follow it in a path.
    @router.post(
        "/libraries/{owner}/{repo}/versions/reimport",
        status_code=status.HTTP_202_ACCEPTED,
        responses={
            status.HTTP_202_ACCEPTED: {
                "headers": {
                    "Location": {
                        "description": "The import job: `/api/v1/jobs/{job_id}`.",
                        "schema": {"type": "string"},
                    }
                }
            }
        },
    )
    async def reimport(
        owner: str, repo: str, body: ReimportVersionBody, request: Request, response: Response
    ) -> ReimportedVersion:
        """Re-import a tag version that moved upstream, at the commit the tag names now.

        This is the confirmation a sync's `tag_moved` asks for: the tag is checked again and its
        import queued (`Location` is the job); the version keeps serving the old commit until the
        import has finished, and its error clears with it. 404 for an unknown library or version,
        422 `not_a_tag` for a branch (a sync follows it) or a commit, 409 `tag_not_moved` when the
        tag still names the commit the version serves, 422 `ref_deleted` when the tag is gone
        upstream, 409 `version_importing` when an import of it is queued or running, and the 422
        codes of reading a repository (`repository_unreachable`, `credentials_required`, ...).

        Args:
            owner: The library ID's owner.
            repo: The library ID's repository name.
            body: The tag version.
            request: The HTTP request, for the job's URL.
            response: The HTTP response, for the `Location` header.

        Returns:
            The commits the version moves between and the queued import.
        """
        reimported = await reimport_version(
            ReimportVersionCommand(library=f"/{owner}/{repo}".lower(), ref=body.ref)
        )
        response.headers["Location"] = request.url_for("get_job", job_id=reimported.job_id).path
        return reimported


def add_sync_route(
    router: APIRouter,
    *,
    sync_library: SyncLibrary,
) -> None:
    """Add the route that re-syncs a library's branch versions.

    Args:
        router: The router the routes are added to.
        sync_library: Re-syncs a library's branch versions.
    """

    @router.post(
        "/libraries/{owner}/{repo}/sync",
        responses={
            status.HTTP_200_OK: {"description": "Nothing was queued: every version is up to date."},
            status.HTTP_202_ACCEPTED: {
                "description": "Imports of the moved branches are queued.",
                "headers": {
                    "Location": {
                        "description": (
                            "The import job (`/api/v1/jobs/{job_id}`) when one was queued, else "
                            "the library's jobs (`/api/v1/libraries/{owner}/{repo}/jobs`)."
                        ),
                        "schema": {"type": "string"},
                    }
                },
            },
        },
    )
    async def sync(owner: str, repo: str, request: Request, response: Response) -> SyncedLibrary:
        """Re-sync the library's branch versions: import the ones whose tip moved.

        Only changed articles are re-chunked. Commits are never checked and tags never moved:
        a tag that still names its commit is `pinned`. Read each version's `status`, not the HTTP
        status, for what happened to it: `up_to_date`, `queued`, `importing` (an import of it is
        already queued or running), `failed` with an `error_code`: `ref_deleted` (the branch or
        tag is gone upstream), `tag_moved` (the tag names another commit now; it is reported,
        and re-imported only when confirmed with `versions/reimport`) or `unexpected` (its
        import could not be queued). Every version keeps what it served. Queued imports answer
        202, anything else 200. 409 `version_importing` when a running import left nothing
        queued. 422 when the remote cannot be read, mostly `repo_unreachable` (deleted, private,
        moved or down; also a login prompt for a library without a credential) or `auth_failed`
        (the credential was refused or cannot be read).
        Other codes are possible: `host_key_changed` (the SSH host key changed, possibly a man
        in the middle) and `git_not_installed`; any 422 means nothing was fetched. The failed
        jobs recorded for it are named in the message.

        Args:
            owner: The library ID's owner.
            repo: The library ID's repository name.
            request: The HTTP request, for the jobs' URLs.
            response: The HTTP response, for the status and the `Location` header.

        Returns:
            What happened to each version.
        """
        synced = await sync_library(SyncLibraryCommand(library=f"/{owner}/{repo}".lower()))
        queued = [v.job_id for v in synced.versions if v.status is SyncStatus.QUEUED]
        if queued:
            response.status_code = status.HTTP_202_ACCEPTED
            response.headers["Location"] = (
                request.url_for("get_job", job_id=queued[0]).path
                if len(queued) == 1
                else request.url_for("list_library_jobs", owner=owner, repo=repo).path
            )
        return synced
