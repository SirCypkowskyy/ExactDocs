"""Routes of what starts a sync without a person: scheduled checks and webhooks."""

from collections.abc import Awaitable, Callable

from fastapi import APIRouter, Depends, HTTPException, Request, status

from exactdocs.ingestion.constants._dtos import SET_AUTO_SYNC_DESCRIPTION
from exactdocs.ingestion.constants._webhooks import MAX_WEBHOOK_BYTES
from exactdocs.ingestion.dtos import (
    AutoSyncIn,
    AutoSyncOut,
    DisableAutoSyncCommand,
    GetAutoSyncQuery,
    ReceiveWebhookCommand,
    SetAutoSyncCommand,
    WebhookCreated,
    WebhookOut,
    WebhookQuery,
    WebhookReceipt,
)
from exactdocs.ingestion.ports.driving import (
    DisableAutoSync,
    DisableWebhook,
    GetAutoSync,
    GetWebhook,
    ReceiveWebhook,
    SetAutoSync,
    SetWebhook,
)


def build_auto_sync_router(
    *, get_auto_sync: GetAutoSync, set_auto_sync: SetAutoSync, disable_auto_sync: DisableAutoSync
) -> APIRouter:
    """Build the routes of a library's scheduled check (SYNC-02).

    Args:
        get_auto_sync: Reads a library's scheduled check.
        set_auto_sync: Turns it on, or changes it.
        disable_auto_sync: Turns it off.

    Returns:
        The router.
    """
    router = APIRouter(tags=["ingestion"])
    path = "/libraries/{owner}/{repo}/auto-sync"

    @router.get(path, name="get_auto_sync")
    async def get_schedule(owner: str, repo: str) -> AutoSyncOut:
        """Say how the library is checked on its own (`enabled` false: never) and how it went.

        Args:
            owner: The library ID's owner.
            repo: The library ID's repository name.

        Returns:
            The library's schedule.
        """
        return await get_auto_sync(GetAutoSyncQuery(library=f"/{owner}/{repo}"))

    @router.put(path, name="set_auto_sync", description=SET_AUTO_SYNC_DESCRIPTION)
    async def set_schedule(owner: str, repo: str, body: AutoSyncIn) -> AutoSyncOut:
        """Check the library on its own; the route's description is ``SET_AUTO_SYNC_DESCRIPTION``.

        Args:
            owner: The library ID's owner.
            repo: The library ID's repository name.
            body: The whole schedule.

        Returns:
            The schedule as stored.
        """
        return await set_auto_sync(
            SetAutoSyncCommand(library=f"/{owner}/{repo}", **body.model_dump())
        )

    @router.delete(path, name="disable_auto_sync")
    async def disable_schedule(owner: str, repo: str) -> AutoSyncOut:
        """Stop checking the library on its own; every version, `auto` ones too, stays.

        Args:
            owner: The library ID's owner.
            repo: The library ID's repository name.

        Returns:
            The schedule, now off.
        """
        return await disable_auto_sync(DisableAutoSyncCommand(library=f"/{owner}/{repo}"))

    return router


async def _capped_body(request: Request) -> bytes:
    """Read the raw body, refusing (413) one above ``MAX_WEBHOOK_BYTES`` before reading it all.

    Args:
        request: The HTTP request.

    Returns:
        The body, exactly as sent.

    Raises:
        HTTPException: 413 when the body (or its announced length) is too large.
    """
    detail = f"a webhook body is at most {MAX_WEBHOOK_BYTES} bytes"
    announced = request.headers.get("content-length", "")
    if announced.isdigit() and int(announced) > MAX_WEBHOOK_BYTES:
        raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, detail)
    body = bytearray()
    async for chunk in request.stream():
        body += chunk
        if len(body) > MAX_WEBHOOK_BYTES:
            raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, detail)
    return bytes(body)


def build_webhook_router(*, receive_webhook: ReceiveWebhook) -> APIRouter:
    """Build the route forges send their pushes to; it needs no caller, only the secret.

    Args:
        receive_webhook: Verifies a delivery and queues its ``push`` jobs.

    Returns:
        The router.
    """
    router = APIRouter(tags=["ingestion"])

    @router.post(
        "/webhooks/{owner}/{repo}",
        name="receive_webhook",
        status_code=status.HTTP_202_ACCEPTED,
        responses={
            status.HTTP_413_CONTENT_TOO_LARGE: {
                "description": f"The body is larger than {MAX_WEBHOOK_BYTES} bytes."
            }
        },
        openapi_extra={
            "requestBody": {
                "required": True,
                "description": "The forge's push payload, signed as it was sent.",
                "content": {"application/json": {"schema": {"type": "object"}}},
            }
        },
    )
    async def receive(owner: str, repo: str, request: Request) -> WebhookReceipt:
        """Receive a push from GitHub, GitLab or Bitbucket; the sync runs later, as a job.

        Set this URL in the forge's webhook settings, with the secret from `PUT
        /libraries/{owner}/{repo}/webhook`, for push events (and tag pushes). The signature is
        checked over the raw body: GitHub's `X-Hub-Signature-256`, Bitbucket's
        `X-Hub-Signature` (both `sha256=`, HMAC-SHA256), GitLab's `X-Gitlab-Token`. Every
        refusal is the same 401 `invalid_signature`: no or a wrong signature, an unknown forge, a
        library without a webhook, or no such library. 413 above the size cap, 400
        `missing_delivery_id` for a signed delivery without a delivery ID. A push to a branch
        version queues a sync of that branch, a tag the library's auto-sync `tag_pattern`
        matches queues its auto-import: 202 `queued`. A delivery seen before answers 202
        `duplicate`, anything else (an untracked branch, a tag without auto-import, a ping) 202
        `ignored`. Only ref names are read from the payload: the job asks the repository itself.

        Args:
            owner: The library ID's owner.
            repo: The library ID's repository name.
            request: The HTTP request: its headers and raw body.

        Returns:
            What the delivery led to.
        """
        body = await _capped_body(request)
        return await receive_webhook(
            ReceiveWebhookCommand(
                library=f"/{owner}/{repo}", headers=dict(request.headers.items()), body=body
            )
        )

    return router


def build_webhook_settings_router(
    *,
    get_webhook: GetWebhook,
    set_webhook: SetWebhook,
    disable_webhook: DisableWebhook,
    require_operator: Callable[[Request], Awaitable[object]],
) -> APIRouter:
    """Build the routes that turn a library's push webhook on, rotate and off (operators only).

    Every route needs an operator signed in with a session, not an API token: the answer of
    `PUT` holds a secret.

    Args:
        get_webhook: Says whether a library's webhook is on.
        set_webhook: Creates or rotates the secret.
        disable_webhook: Forgets the secret.
        require_operator: Refuses a request without a session cookie (401) or of a caller who
            is not an operator (403).

    Returns:
        The router.
    """
    router = APIRouter(tags=["ingestion"], dependencies=[Depends(require_operator)])
    path = "/libraries/{owner}/{repo}/webhook"

    def url_of(request: Request, owner: str, repo: str) -> str:
        """Return where the forge sends this library's pushes.

        Args:
            request: The HTTP request, for the server's address.
            owner: The library ID's owner.
            repo: The library ID's repository name.

        Returns:
            The absolute URL of the receiving route.
        """
        return str(request.url_for("receive_webhook", owner=owner.lower(), repo=repo.lower()))

    @router.get(path, name="get_webhook")
    async def get_one(owner: str, repo: str, request: Request) -> WebhookOut:
        """Say whether the library's push webhook is on, its URL and when its secret was made.

        The secret is never returned again: rotate it with `PUT` if it was lost.

        Args:
            owner: The library ID's owner.
            repo: The library ID's repository name.
            request: The HTTP request, for the webhook's URL.

        Returns:
            The webhook, without its secret.
        """
        found = await get_webhook(WebhookQuery(library=f"/{owner}/{repo}"))
        if not found.enabled:
            return found
        return found.model_copy(update={"url": url_of(request, owner, repo)})

    @router.put(path, name="set_webhook")
    async def set_one(owner: str, repo: str, request: Request) -> WebhookCreated:
        """Create or rotate the library's webhook secret; the old one stops working at once.

        The answer holds the secret (32 random bytes, URL-safe) and the URL to set in the
        forge's webhook settings. It is shown this once: `GET` never returns it.

        Args:
            owner: The library ID's owner.
            repo: The library ID's repository name.
            request: The HTTP request, for the webhook's URL.

        Returns:
            The webhook with its secret.
        """
        created = await set_webhook(WebhookQuery(library=f"/{owner}/{repo}"))
        return created.model_copy(update={"url": url_of(request, owner, repo)})

    @router.delete(path, name="disable_webhook")
    async def disable(owner: str, repo: str) -> WebhookOut:
        """Turn the library's push webhook off: every delivery is refused from now on.

        Args:
            owner: The library ID's owner.
            repo: The library ID's repository name.

        Returns:
            The webhook, now off.
        """
        return await disable_webhook(WebhookQuery(library=f"/{owner}/{repo}"))

    return router
