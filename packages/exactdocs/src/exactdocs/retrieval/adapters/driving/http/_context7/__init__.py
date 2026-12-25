"""context7's REST API (``/c7``): its JSON shapes and its routes."""

from exactdocs.retrieval.adapters.driving.http._context7._routes import context7_routes
from exactdocs.retrieval.adapters.driving.http._context7._shapes import C7Library

__all__ = ["C7Library", "context7_routes"]
