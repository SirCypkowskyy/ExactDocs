"""Add retrieval's settings routers, each with the dependency that says who may call it."""

from collections.abc import Awaitable, Callable

from fastapi import APIRouter, Depends

from exactdocs.bootstrap.container import Container
from exactdocs.identity.adapters.driving import http as identity_http
from exactdocs.retrieval.adapters.driving import http as retrieval_http


def include_mode_routers(
    protected: APIRouter,
    container: Container,
    *,
    caller: Callable[..., Awaitable[str]],
    session_caller: identity_http.CurrentCaller,
) -> None:
    """Add the routes of a library's retrieval mode, an account's own and the mode rules (#731).

    An account's own mode is its own to set, by session or API token. The rules are a signed-in
    operator's, like the rest of ``/ai``.

    Args:
        protected: The router of the routes that need a caller.
        container: The wired domains.
        caller: The dependency naming the request's account (session or API token).
        session_caller: The dependency that requires a signed-in session.
    """
    protected.include_router(
        retrieval_http.build_library_retrieval_router(
            get_library_retrieval=container.retrieval.get_library_retrieval,
            set_library_retrieval=container.set_library_retrieval,
        )
    )
    protected.include_router(
        retrieval_http.build_account_retrieval_router(
            get_account_retrieval=container.retrieval.get_account_retrieval,
            set_account_retrieval=container.retrieval.set_account_retrieval,
            caller=caller,
        )
    )
    protected.include_router(
        retrieval_http.build_mode_rules_router(
            list_mode_rules=container.retrieval.list_mode_rules,
            save_mode_rule=container.retrieval.save_mode_rule,
            remove_mode_rule=container.retrieval.remove_mode_rule,
        ),
        dependencies=[
            Depends(
                identity_http.build_operator(
                    caller=session_caller, action="manages the retrieval mode rules"
                )
            )
        ],
    )


def include_ai_router(
    protected: APIRouter, container: Container, session_caller: identity_http.CurrentCaller
) -> None:
    """Add ``/ai``: the instance's AI providers, model roles, embedding progress and spend.

    Instance-wide settings and spend (provider keys and URLs, every library's budgets): for a
    signed-in operator only, as ``/users`` is. A library role is no reason to reach them.

    Args:
        protected: The router of the routes that need a caller.
        container: The wired domains.
        session_caller: The dependency that requires a signed-in session.
    """
    protected.include_router(
        retrieval_http.build_ai_router(
            list_providers=container.retrieval.administration.list_providers,
            get_provider=container.retrieval.administration.get_provider,
            save_provider=container.save_provider,
            delete_provider=container.retrieval.administration.delete_provider,
            check_provider=container.retrieval.administration.check_provider,
            list_roles=container.retrieval.administration.list_roles,
            set_role_thinking=container.retrieval.administration.set_role_thinking,
            estimate_embedding=container.retrieval.estimate_embedding,
            get_embedding_progress=container.retrieval.get_embedding_progress,
            get_ai_usage=container.retrieval.get_ai_usage,
            get_spend_history=container.retrieval.get_spend_history,
        ),
        dependencies=[
            Depends(
                identity_http.build_operator(
                    caller=session_caller, action="manages the instance's AI settings"
                )
            )
        ],
    )
