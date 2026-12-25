"""REST adapter for ingestion (consumed by the web UI).

``_router`` puts together the routes of libraries and jobs; the other routers, ``_triggers`` and
the job statistics in ``_jobs``, are added by bootstrap.
"""

from exactdocs.ingestion.adapters.driving.http._jobs import build_stats_router
from exactdocs.ingestion.adapters.driving.http._router import build_router
from exactdocs.ingestion.adapters.driving.http._triggers import (
    build_auto_sync_router,
    build_webhook_router,
    build_webhook_settings_router,
)

__all__ = [
    "build_auto_sync_router",
    "build_router",
    "build_stats_router",
    "build_webhook_router",
    "build_webhook_settings_router",
]
