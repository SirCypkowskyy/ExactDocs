"""``exactdocs`` command line."""

from exactdocs.bootstrap.cli.commands.registry import app
from exactdocs.bootstrap.container import Container
from exactdocs.bootstrap.http import create_app
from exactdocs.bootstrap.network.outbound import publish as publish_outbound
from exactdocs.bootstrap.settings import Settings


def asgi_app() -> object:
    """ASGI factory used by uvicorn (also with ``--reload``).

    Returns:
        The app.
    """
    return create_app(Container.build(Settings()))


def _publish_outbound() -> None:
    """Hand the outbound settings to the libraries that read only the environment (#538).

    Best effort: when the settings are invalid, the command run next says so itself.
    """
    try:
        network = Settings().outbound()
    except ValueError:  # pydantic's ValidationError too
        return
    publish_outbound(network)


def main() -> None:
    """Console-script entry point."""
    _publish_outbound()
    app()
