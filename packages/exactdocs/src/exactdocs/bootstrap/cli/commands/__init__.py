"""Import the local and remote groups to register their commands on the shared app."""

from exactdocs.bootstrap.cli.commands import local, remote
from exactdocs.bootstrap.cli.commands.entry import asgi_app, main
from exactdocs.bootstrap.cli.commands.registry import app

__all__ = ["app", "asgi_app", "local", "main", "remote"]
