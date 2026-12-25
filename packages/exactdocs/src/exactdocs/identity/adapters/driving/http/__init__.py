"""REST adapter for identity: setup, sessions, "who is the caller", tokens and the users page.

Each module builds the routers of one topic; bootstrap picks who may call them.
"""

from exactdocs.identity.adapters.driving.http._access import (
    build_access_log_router,
    build_role_rules_router,
)
from exactdocs.identity.adapters.driving.http._account import (
    build_account_router,
    build_preferences_router,
)
from exactdocs.identity.adapters.driving.http._callers import (
    CurrentCaller,
    build_current_caller,
    build_operator,
    build_session_caller,
)
from exactdocs.identity.adapters.driving.http._external import (
    build_external_sign_in_router,
    build_provider_icon_router,
)
from exactdocs.identity.adapters.driving.http._grants import build_grants_router
from exactdocs.identity.adapters.driving.http._sign_in import build_router
from exactdocs.identity.adapters.driving.http._tokens import (
    build_all_tokens_router,
    build_tokens_router,
)
from exactdocs.identity.adapters.driving.http._users import build_users_router

__all__ = [
    "CurrentCaller",
    "build_access_log_router",
    "build_account_router",
    "build_all_tokens_router",
    "build_current_caller",
    "build_external_sign_in_router",
    "build_grants_router",
    "build_operator",
    "build_preferences_router",
    "build_provider_icon_router",
    "build_role_rules_router",
    "build_router",
    "build_session_caller",
    "build_tokens_router",
    "build_users_router",
]
