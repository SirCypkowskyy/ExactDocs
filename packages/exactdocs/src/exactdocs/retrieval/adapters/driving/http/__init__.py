"""REST adapter for retrieval.

Each module builds the routes of one topic; bootstrap picks who may call them.
"""

from exactdocs.retrieval.adapters.driving.http._context7 import C7Library
from exactdocs.retrieval.adapters.driving.http._library_modes import (
    LibraryRetrievalIn,
    build_library_retrieval_router,
)
from exactdocs.retrieval.adapters.driving.http._modes import (
    AccountRetrievalIn,
    build_account_retrieval_router,
    build_mode_rules_router,
)
from exactdocs.retrieval.adapters.driving.http._providers import build_ai_router
from exactdocs.retrieval.adapters.driving.http._searching import build_router

__all__ = [
    "AccountRetrievalIn",
    "C7Library",
    "LibraryRetrievalIn",
    "build_account_retrieval_router",
    "build_ai_router",
    "build_library_retrieval_router",
    "build_mode_rules_router",
    "build_router",
]
