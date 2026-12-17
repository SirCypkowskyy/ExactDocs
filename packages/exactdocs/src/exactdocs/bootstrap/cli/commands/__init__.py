"""Console and ASGI entry points for ExactDocs."""

from exactdocs.bootstrap.cli.commands.entry import asgi_app, main
from exactdocs.bootstrap.cli.commands.registry import app

__all__ = ["app", "asgi_app", "main"]
