"""Add identity's routers, each with the dependency that says who may call it."""

from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import APIRouter, Depends

from exactdocs.bootstrap.access.caller import bind_caller, reset_caller
from exactdocs.bootstrap.container import Container
from exactdocs.bootstrap.serving.release_check import build_release_router
from exactdocs.catalog.dtos import GetLibraryQuery
from exactdocs.identity.adapters.driving import http as identity_http
from exactdocs.identity.dtos import AccountSummary, ApiTokenIdentity
from exactdocs.ingestion.adapters.driving import http as ingestion_http
from exactdocs.usage.adapters.driving import http as usage_http


def include_sign_in_routers(v1: APIRouter, container: Container) -> None:
    """Add the routes of setup and sign-in, reachable without a caller.

    Setup, sign-in, state and sign-out, and the token login. Then sign-in through an identity
    provider: the browser navigations to and back from the provider (behind the setup guard too),
    and the providers' own icons, which the sign-in page shows to people not signed in yet.

    Args:
        v1: The ``/api/v1`` router.
        container: The wired domains.
    """
    v1.include_router(
        identity_http.build_router(
            create_first_admin=container.identity.create_first_admin,
            sign_in=container.identity.sign_in,
            sign_out=container.identity.sign_out,
            get_session_state=container.identity.get_session_state,
            login_for_token=container.identity.login_for_token,
            secure_cookies=container.settings.cookies_always_secure,
        )
    )
    v1.include_router(
        identity_http.build_external_sign_in_router(
            start_external_sign_in=container.identity.start_external_sign_in,
            finish_external_sign_in=container.identity.finish_external_sign_in,
            secure_cookies=container.settings.cookies_always_secure,
        )
    )
    v1.include_router(
        identity_http.build_provider_icon_router(
            get_provider_icon=container.identity.get_provider_icon
        )
    )


def include_session_routers(v1: APIRouter, container: Container) -> identity_http.CurrentCaller:
    """Add the routes of tokens and users, which take a signed-in session and never an API token.

    ``/tokens`` (a leaked token must not mint its own successor) and ``/users`` (nor create
    accounts; operators only).

    Args:
        v1: The ``/api/v1`` router.
        container: The wired domains.

    Returns:
        The dependency that requires a signed-in session, for other routes to use.
    """
    session_caller = identity_http.build_session_caller(
        identify_caller=container.identity.identify_caller,
        identify_access=container.identity.identify_access_caller,
    )
    v1.include_router(
        identity_http.build_tokens_router(
            create_token=container.identity.create_token,
            list_tokens=container.identity.list_tokens,
            revoke_token=container.identity.revoke_token,
            session_caller=session_caller,
        )
    )
    v1.include_router(
        identity_http.build_users_router(
            list_users=container.identity.list_users,
            create_user=container.identity.create_user,
            set_user_disabled=container.identity.set_user_disabled,
            reset_password=container.identity.reset_password,
            session_caller=session_caller,
        )
    )
    v1.include_router(
        identity_http.build_all_tokens_router(
            list_all_tokens=container.identity.list_all_tokens, session_caller=session_caller
        )
    )
    return session_caller


def include_operator_and_account_routers(
    v1: APIRouter, container: Container, session_caller: identity_http.CurrentCaller
) -> None:
    """Add the operators' other routes and ``/account``: a signed-in session, never an API token.

    The role rules, ``/access-log``, ``/stats/usage`` and the switch of the release check are for
    operators only. A leaked token must not change the password of the account it acts as.

    Args:
        v1: The ``/api/v1`` router.
        container: The wired domains.
        session_caller: The dependency that requires a signed-in session.
    """
    v1.include_router(
        identity_http.build_role_rules_router(
            list_role_rules=container.identity.list_role_rules,
            add_role_rule=container.identity.add_role_rule,
            remove_role_rule=container.identity.remove_role_rule,
            session_caller=session_caller,
        )
    )
    v1.include_router(
        identity_http.build_access_log_router(
            list_access_log=container.identity.list_access_log, session_caller=session_caller
        )
    )
    v1.include_router(
        usage_http.build_stats_router(
            get_usage_stats=container.usage.get_usage_stats,
            require_operator=identity_http.build_operator(
                caller=session_caller, action="reads the instance's usage"
            ),
        )
    )
    v1.include_router(
        build_release_router(check=container.release_check),
        dependencies=[
            Depends(
                identity_http.build_operator(
                    caller=session_caller, action="switches the release check"
                )
            )
        ],
    )
    v1.include_router(
        identity_http.build_account_router(
            change_password=container.identity.change_password,
            list_account_providers=container.identity.list_account_providers,
            start_account_link=container.identity.start_account_link,
            unlink_provider=container.identity.unlink_provider,
            session_caller=session_caller,
            secure_cookies=container.settings.cookies_always_secure,
        )
    )


def protected_router(
    container: Container, current_caller: identity_http.CurrentCaller
) -> APIRouter:
    """Build the router of everything that needs a caller, with grants, preferences and stats.

    Every route of it names the caller to the library roles (``bind_caller``), so each use case
    it reaches checks the role of whoever is calling.

    Args:
        container: The wired domains.
        current_caller: The dependency that names the calling account (session or API token).

    Returns:
        The router; domain routers are added to it.
    """

    async def bind_account(
        account: Annotated[AccountSummary, Depends(current_caller)],
    ) -> AsyncIterator[None]:
        """Tell the library roles whose request this is.

        Args:
            account: The caller (FastAPI runs ``current_caller`` once per request).

        Yields:
            Control to the protected request.
        """
        binding = bind_caller(
            account.id,
            api_identity=account if isinstance(account, ApiTokenIdentity) else None,
            username=account.username,
        )
        try:
            yield
        finally:
            reset_caller(binding)

    async def require_library(library: str) -> None:
        """Check a sharing request's live read access before revealing its grants.

        Args:
            library: The requested library ID.
        """
        await container.catalog.get_library(GetLibraryQuery(id=library))

    router = APIRouter(dependencies=[Depends(current_caller), Depends(bind_account)])
    router.include_router(
        identity_http.build_grants_router(
            list_grants=container.identity.list_library_grants,
            grant_role=container.identity.grant_library_role,
            revoke_role=container.identity.revoke_library_role,
            list_access_log=container.identity.list_library_access_log,
            transfer=container.identity.transfer_library,
            caller=current_caller,
            require_library=require_library,
        )
    )
    # Job statistics (#512): every library's jobs, so operators only (a session or a token).
    router.include_router(
        ingestion_http.build_stats_router(
            get_job_stats=container.ingestion.get_job_stats,
            require_operator=identity_http.build_operator(
                caller=current_caller, action="reads the job statistics"
            ),
        )
    )
    router.include_router(
        identity_http.build_preferences_router(
            get_preferences=container.identity.get_preferences,
            save_preferences=container.identity.save_preferences,
            caller=current_caller,
        )
    )
    return router
