"""REST adapter for the catalog (consumed by the web UI)."""

from exactdocs.catalog.adapters.driving.http._router import build_router

__all__ = ["build_router"]
