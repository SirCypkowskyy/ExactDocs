"""Add ingestion's routers: libraries and their jobs, and what starts a sync without a person."""

from collections.abc import Awaitable, Callable
from typing import Annotated

from fastapi import APIRouter, Depends, Request

from exactdocs.bootstrap.container import Container
from exactdocs.identity.adapters.driving import http as identity_http
from exactdocs.identity.constants import SESSION_COOKIE
from exactdocs.identity.dtos import AccountSummary
from exactdocs.identity.models import Role, hash_token
from exactdocs.ingestion.adapters.driving import http as ingestion_http
from exactdocs_kernel import ForbiddenError


def _username_of(
    current_caller: identity_http.CurrentCaller,
) -> Callable[..., Awaitable[str]]:
    """Return a FastAPI dependency naming the user of the request (who cancelled a job).

    Args:
        current_caller: The dependency that names the calling account.

    Returns:
        The dependency; FastAPI runs ``current_caller`` once per request.
    """

    async def username(account: Annotated[AccountSummary, Depends(current_caller)]) -> str:
        """Name the caller as people see it.

        Args:
            account: The caller.

        Returns:
            Its user name.
        """
        return account.username

    return username


def include_library_routers(
    protected: APIRouter,
    container: Container,
    *,
    current_caller: identity_http.CurrentCaller,
    require_session: Callable[[Request], Awaitable[None]],
    session_caller: identity_http.CurrentCaller,
) -> None:
    """Add the routes that add, change and remove libraries, and read their jobs.

    Args:
        protected: The router of the routes that need a caller.
        container: The wired application.
        current_caller: The dependency that names the calling account (session or API token).
        require_session: The dependency that refuses an API token.
        session_caller: The dependency that names the account signed in with a session.
    """
    admin_only = identity_http.build_operator(
        caller=session_caller, action="reads repositories with the GitHub App"
    )

    async def admin_session(request: Request) -> str:
        """Let only an ``admin`` signed in with a session cookie through, and name the session.

        Args:
            request: The HTTP request, for its session cookie.

        Returns:
            The account and a hash of its session: the same for the same browser until it signs
            out, and of no use to sign in with. Someone signed in without a session cookie, as
            through Cloudflare Access, has the same one in every browser: that of their account.
        """
        token = request.cookies.get(SESSION_COOKIE)
        account = await session_caller(request, token)
        await admin_only(account)
        return f"{account.id}:{hash_token(token or '')}"

    protected.include_router(
        ingestion_http.build_router(
            get_job=container.ingestion.get_job,
            get_library_access=container.ingestion.get_library_access,
            list_latest_jobs=container.ingestion.list_latest_jobs,
            list_jobs=container.ingestion.list_jobs,
            list_library_jobs=container.ingestion.list_library_jobs,
            check_repository=container.ingestion.check_repository,
            list_repository_refs=container.ingestion.list_repository_refs,
            preview_repository=container.ingestion.preview_repository,
            add_library=container.ingestion.add_library,
            add_version=container.ingestion.add_version,
            require_session=require_session,
            require_admin_session=admin_session,
            remove_version=container.ingestion.remove_version,
            remove_library=container.ingestion.remove_library,
            sync_library=container.ingestion.sync_library,
            reimport_version=container.ingestion.reimport_version,
            replace_credential=container.ingestion.replace_credential,
            tag_article=container.ingestion.tag_article,
            update_library_settings=container.ingestion.update_library_settings,
            plan_sources=container.ingestion.plan_sources,
            apply_sources=container.ingestion.apply_sources,
            # A session or a token: a leaked admin token can already add and remove libraries.
            require_operator=identity_http.build_operator(
                caller=current_caller, action="applies a sources file"
            ),
            cancel_job=container.ingestion.cancel_job,
            caller_name=_username_of(current_caller),
        )
    )
    protected.include_router(
        ingestion_http.build_github_app_router(
            check_app_installation=container.ingestion.check_app_installation,
            connect_github_app=container.ingestion.connect_github_app,
            finish_github_app_setup=container.ingestion.finish_github_app_setup,
            list_app_repositories=container.ingestion.list_app_repositories,
            get_library_installation_page=container.ingestion.get_library_installation_page,
            list_github_apps=container.ingestion.list_github_apps,
            remove_github_app=container.ingestion.remove_github_app,
            start_github_app_setup=container.ingestion.start_github_app_setup,
            admin_session=admin_session,
        )
    )


def include_sync_triggers(
    container: Container,
    *,
    v1: APIRouter,
    protected: APIRouter,
    session_caller: identity_http.CurrentCaller,
) -> None:
    """Add what starts a sync without a person (the scheduled check, push webhooks), then mount.

    The routes that set a webhook secret are for operators, as ``/users`` is: an ``admin``
    signed in with a session cookie (an API token is refused with 401, anyone else with 403),
    since the answer of `PUT` reveals the secret. ``protected`` is then added to ``v1``, and
    after it the route a forge pushes to, which needs no caller, only the library's webhook
    secret (checked by the domain).

    Args:
        container: The wired application.
        v1: The ``/api/v1`` router, reachable without a caller.
        protected: The routes that need a caller; complete once this returns.
        session_caller: The dependency that requires a signed-in session.
    """

    async def require_operator(request: Request) -> None:
        """Let only an ``admin`` signed in with a session cookie through.

        Args:
            request: The HTTP request, for its session cookie.

        Raises:
            ForbiddenError: The account is not an ``admin``.
        """
        account = await session_caller(request, request.cookies.get(SESSION_COOKIE))
        if account.role is not Role.ADMIN:
            message = "only an admin manages a library's webhook"
            raise ForbiddenError(message)

    protected.include_router(
        ingestion_http.build_auto_sync_router(
            get_auto_sync=container.ingestion.get_auto_sync,
            set_auto_sync=container.ingestion.set_auto_sync,
            disable_auto_sync=container.ingestion.disable_auto_sync,
        )
    )
    protected.include_router(
        ingestion_http.build_webhook_settings_router(
            get_webhook=container.ingestion.get_webhook,
            set_webhook=container.ingestion.set_webhook,
            disable_webhook=container.ingestion.disable_webhook,
            require_operator=require_operator,
        )
    )
    v1.include_router(protected)
    v1.include_router(
        ingestion_http.build_webhook_router(receive_webhook=container.ingestion.receive_webhook)
    )
