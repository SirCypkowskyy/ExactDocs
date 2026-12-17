"""Serve HTTP or stdio after checking the instance can start."""

import asyncio
from typing import Annotated

import uvicorn
from cyclopts import Parameter

from exactdocs.bootstrap.cli.commands.local import runtime
from exactdocs.bootstrap.cli.commands.local.runtime import local_error
from exactdocs.bootstrap.cli.constants import SHUTDOWN_GRACE_SECONDS
from exactdocs.bootstrap.container import Container, ReadOnlyContainer
from exactdocs.bootstrap.errors import StartupError
from exactdocs.bootstrap.http import create_app
from exactdocs.bootstrap.mcp import build_stdio_mcp
from exactdocs.bootstrap.settings import Settings
from exactdocs.bootstrap.telemetry.setup import start_telemetry
from exactdocs.ingestion.adapters.driven.git_cli import GitCli
from exactdocs.ingestion.errors import GitNotInstalledError


def serve(
    *,
    stdio: Annotated[
        bool,
        Parameter(
            help="Serve MCP over stdio instead of HTTP: read-only, needs an existing database."
        ),
    ] = False,
    host: Annotated[str | None, Parameter(help="HTTP only: address to bind.")] = None,
    port: Annotated[int | None, Parameter(help="HTTP only: port to listen on.")] = None,
    reload: Annotated[bool, Parameter(help="HTTP only: restart on code changes.")] = False,
) -> None:
    """Run the server: web UI + REST API + MCP over HTTP, or MCP only over stdio.

    Args:
        stdio: Serve MCP over stdio instead of HTTP: read-only, needs an existing database.
        host: HTTP only: address to bind.
        port: HTTP only: port to listen on.
        reload: HTTP only: restart on code changes.

    Raises:
        SystemExit: An HTTP option is given with --stdio.
    """
    settings = Settings()
    if stdio:
        if host or port or reload:
            message = "exactdocs: --host, --port and --reload are HTTP options; --stdio has none"
            raise SystemExit(message)
        asyncio.run(_serve_stdio(settings))
        return
    _check_startup(settings)
    uvicorn.run(
        "exactdocs.bootstrap.cli.commands.entry:asgi_app",
        factory=True,
        host=host or settings.host,
        port=port or settings.port,
        reload=reload,
        # SQLite: one process, it alone runs jobs and their recovery and its tag lock orders
        # re-tags; uvicorn would otherwise start WEB_CONCURRENCY workers. PostgreSQL: each worker
        # is a process of its own, with its own DBOS executor and the database's advisory locks,
        # so WEB_CONCURRENCY decides (docs/architecture/jobs/postgresql.md).
        workers=None if settings.uses_postgres else 1,
        # PostgreSQL: a process that lost its executor slot stops itself with SIGTERM; open MCP
        # streams must not keep it alive (and its DBOS threads polling) for long.
        timeout_graceful_shutdown=SHUTDOWN_GRACE_SECONDS if settings.uses_postgres else None,
        proxy_headers=True,
        forwarded_allow_ips=settings.forwarded_allow_ips,
    )


async def _serve_stdio(settings: Settings) -> None:
    """Serve MCP over stdio from the existing database, read-only.

    Telemetry is off unless ``EXACTDOCS_TELEMETRY=otlp``, and never on stdout. No ``/metrics``:
    there is nowhere to serve it.

    Args:
        settings: The server's settings.

    Raises:
        SystemExit: The database cannot be opened or is not current.
    """
    start_telemetry(settings)
    try:
        container = ReadOnlyContainer.build(settings)
        async with container.running():  # no worker, no migration: the HTTP server owns both
            await build_stdio_mcp(container).run_stdio_async(show_banner=False)
    except StartupError as exc:
        raise SystemExit(local_error(exc)) from exc


def _check_startup(settings: Settings) -> None:
    """Fail before uvicorn starts (and before any reload worker) instead of with a traceback.

    Args:
        settings: The server's settings.

    Raises:
        SystemExit: ``git`` is not installed, or the instance cannot start with these settings.
    """
    try:
        GitCli.locate()  # imports need git; --stdio only reads, so it skips this check
    except GitNotInstalledError as exc:
        message = (
            f"exactdocs: {exc}. Install it (apt install git, brew install git, "
            "or https://git-scm.com) and run again. For read-only MCP use: exactdocs serve --stdio"
        )
        raise SystemExit(message) from exc
    runtime.build(settings)  # opens no connection, so there is nothing to release


def asgi_app() -> object:
    """Build the HTTP app in the serving process.

    Returns:
        The configured server application.
    """
    return create_app(Container.build(Settings()))
