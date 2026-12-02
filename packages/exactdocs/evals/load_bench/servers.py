"""The servers under load: ``exactdocs serve`` as shipped, on SQLite or on PostgreSQL.

One server is one ``exactdocs serve`` command on one port, as an operator starts it. On SQLite it
always runs one process (``serve`` ignores ``WEB_CONCURRENCY`` there); on PostgreSQL uvicorn starts
``WEB_CONCURRENCY`` worker processes that share the port, so several processes answer behind one
address, as the compose example's ``WEB_CONCURRENCY`` does (docs/deployment/postgresql.md).

Its first admin is created through the API and an API token minted for the load, which then
searches as that account, as an agent with a token does.
"""

import contextlib
import os
import secrets
import socket
import subprocess
import sys
import time
from collections.abc import Generator
from dataclasses import dataclass
from pathlib import Path
from typing import Final

import httpx
import psycopg
from psycopg import sql
from sqlalchemy.engine import make_url

from load_bench.load import serving_processes

STARTUP_SECONDS: Final[float] = 120.0
"""How long a server may take to have every process ready."""
STOP_SECONDS: Final[float] = 30.0
"""How long a server may take to stop before it is killed."""
STARTED: Final[str] = "Application startup complete."
"""What uvicorn logs once per process when it serves."""
CREDENTIALS: Final[dict[str, str]] = {
    "username": "admin",
    "password": "the load benchmark's admin password",
}
"""The first admin the load signs in as (a throwaway instance on loopback)."""
DATABASE_PREFIX: Final[str] = "exactdocs_load_bench_"
"""The throwaway PostgreSQL databases' names start with this."""


@dataclass(frozen=True, slots=True, kw_only=True)
class Server:
    """A running server."""

    url: str
    """``http://127.0.0.1:<port>``."""
    pid: int
    """The ``exactdocs serve`` process; on PostgreSQL its workers are its children."""
    processes: int
    """Processes that serve."""
    token: str
    """An API token of the admin."""
    search_engine: str
    """What ``/healthz`` says answers searches: ``fts5``, ``postgres_fts`` or ``pg_search``."""


def free_port() -> int:
    """A TCP port on loopback that nothing listens on now.

    Returns:
        The port.
    """
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def server_environment(
    data_dir: Path, *, database_url: str | None, processes: int, secret_key: str
) -> dict[str, str]:
    """The ``exactdocs serve`` process's environment.

    This process's environment without any ``EXACTDOCS_`` setting (the benchmark's instance
    must not pick up the machine's), plus the data directory, the database, the processes and a
    secret key. No model is configured, so only BM25 can answer.

    Args:
        data_dir: The instance's data directory.
        database_url: PostgreSQL's URL; ``None`` for SQLite in the data directory.
        processes: ``WEB_CONCURRENCY``.
        secret_key: ``EXACTDOCS_SECRET_KEY``, the same for every process.

    Returns:
        The variables.
    """
    env = {
        k: v
        for k, v in os.environ.items()
        if not k.startswith("EXACTDOCS_") and k != "WEB_CONCURRENCY"
    }
    env |= {
        "EXACTDOCS_DATA_DIR": str(data_dir),
        "EXACTDOCS_SECRET_KEY": secret_key,
        "WEB_CONCURRENCY": str(processes),
    }
    if database_url is not None:
        env["EXACTDOCS_DATABASE_URL"] = database_url
    return env


def started_processes(log: str) -> int:
    """How many processes a server's log says are serving.

    Returns:
        The count of uvicorn's startup lines.
    """
    return log.count(STARTED)


def _token(url: str) -> str:
    """Create the first admin (unless another server on the database did), sign in, mint a token.

    Returns:
        The token's secret.
    """
    with httpx.Client(base_url=url, timeout=60) as client:
        setup = client.post("/api/v1/setup", json=CREDENTIALS)
        if setup.status_code not in {httpx.codes.CREATED, httpx.codes.CONFLICT}:
            setup.raise_for_status()
        client.post("/api/v1/session", json=CREDENTIALS).raise_for_status()
        minted = client.post("/api/v1/tokens", json={"name": "load bench"})
        minted.raise_for_status()
        return str(minted.json()["token"])


@contextlib.contextmanager
def serving(
    data_dir: Path, *, database_url: str | None = None, processes: int = 1, secret_key: str
) -> Generator[Server]:
    """Run ``exactdocs serve`` for the time of a block; stop it after.

    Args:
        data_dir: The instance's data directory (it holds the SQLite database without a URL).
        database_url: PostgreSQL's URL; ``None``: SQLite.
        processes: Processes to serve with (PostgreSQL only; SQLite serves with one).
        secret_key: The instance's secret key.

    Yields:
        The server, every process ready, with a token; ``RuntimeError`` when it stopped or did
        not get ready in time.
    """
    port = free_port()
    data_dir.mkdir(parents=True, exist_ok=True)
    log_path = data_dir.parent / f"serve-{port}.log"
    env = server_environment(
        data_dir, database_url=database_url, processes=processes, secret_key=secret_key
    )
    expected = processes if database_url is not None else 1
    with log_path.open("w", encoding="utf-8") as log:
        process = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "exactdocs",
                "serve",
                "--host",
                "127.0.0.1",
                "--port",
                str(port),
            ],
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=log,
            stderr=subprocess.STDOUT,
        )
        try:
            url = f"http://127.0.0.1:{port}"
            engine = _wait_ready(process, url, log_path, expected)
            check_processes(process.pid, expected)
            yield Server(
                url=url,
                pid=process.pid,
                processes=expected,
                token=_token(url),
                search_engine=engine,
            )
        finally:
            process.terminate()
            try:
                process.wait(timeout=STOP_SECONDS)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


def check_processes(pid: int, expected: int) -> None:
    """Make sure as many processes serve as were asked for, where ``/proc`` can tell.

    Args:
        pid: The ``exactdocs serve`` process.
        expected: The processes it should serve with.

    Raises:
        RuntimeError: Another number serves: the cells would be labelled wrongly.
    """
    if not Path("/proc").is_dir():
        return
    found = serving_processes(pid)
    if len(found) != expected:
        message = f"asked for {expected} serving processes, found {len(found)}: {found}"
        raise RuntimeError(message)


def _wait_ready(process: subprocess.Popen[bytes], url: str, log: Path, expected: int) -> str:
    """Wait until every process logged its startup and ``/healthz`` answers.

    Returns:
        The search engine ``/healthz`` names.

    Raises:
        RuntimeError: The server stopped, or did not get ready in time.
    """
    deadline = time.monotonic() + STARTUP_SECONDS
    while time.monotonic() < deadline:
        if process.poll() is not None:
            message = f"exactdocs serve stopped:\n{log.read_text('utf-8')}"
            raise RuntimeError(message)
        if started_processes(log.read_text("utf-8")) >= expected:
            with contextlib.suppress(httpx.TransportError):
                health = httpx.get(f"{url}/healthz", timeout=5)
                if health.status_code == httpx.codes.OK:
                    return str(health.json().get("search_engine"))
        time.sleep(0.2)
    text = log.read_text("utf-8")
    message = f"exactdocs serve did not get ready in {STARTUP_SECONDS:.0f} s:\n{text}"
    raise RuntimeError(message)


def _plain(url: str, database: str | None = None) -> str:
    """A SQLAlchemy URL as libpq takes it, optionally of another database.

    Returns:
        The URL.
    """
    parsed = make_url(url).set(drivername="postgresql")
    if database is not None:
        parsed = parsed.set(database=database)
    return parsed.render_as_string(hide_password=False)


@contextlib.contextmanager
def postgres_database(admin_url: str) -> Generator[str]:
    """Create an empty database on the server ``admin_url`` names; drop it after the block.

    Args:
        admin_url: A role that may create databases, e.g. ``postgresql://postgres@127.0.0.1/postgres``.

    Yields:
        The new database's URL, for ``EXACTDOCS_DATABASE_URL``.
    """
    name = DATABASE_PREFIX + secrets.token_hex(4)
    with psycopg.connect(_plain(admin_url), autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE DATABASE {} ENCODING 'UTF8'").format(sql.Identifier(name)))
    try:
        yield _plain(admin_url, name)
    finally:
        with psycopg.connect(_plain(admin_url), autocommit=True) as admin:
            admin.execute(
                sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(name))
            )


def postgres_version(url: str) -> str:
    """The PostgreSQL server's version.

    Returns:
        ``server_version``, e.g. ``16.10 (Debian 16.10-1.pgdg13+1)``.
    """
    with psycopg.connect(_plain(url)) as connection:
        row = connection.execute("SHOW server_version").fetchone()
    return str(row[0]) if row else "?"


def secret_key() -> str:
    """A fresh secret key for one run's instance.

    Returns:
        The key.
    """
    return secrets.token_urlsafe(32)
