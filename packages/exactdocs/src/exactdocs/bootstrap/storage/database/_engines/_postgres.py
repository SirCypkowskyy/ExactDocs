"""The engine on PostgreSQL: the URLs it refuses, and the write turn's advisory lock."""

import logging
import os

from sqlalchemy import Connection
from sqlalchemy.engine import URL
from sqlalchemy.exc import OperationalError
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from exactdocs.bootstrap.errors import StartupError
from exactdocs.bootstrap.settings import Settings
from exactdocs.bootstrap.storage.constants import (
    LOCK_NOT_AVAILABLE,
    POSTGRES_DRIVER,
    SECURE_SSLMODES,
    SUPABASE_HOSTS,
    SUPABASE_TRANSACTION_PORT,
    WRITE_LOCK,
    WRITE_LOCK_TIMEOUT_MS,
)
from exactdocs.bootstrap.storage.database._engines._directory import prepare_directory
from exactdocs.bootstrap.storage.database._engines._errors import WriteTurnTimeoutError
from exactdocs.bootstrap.storage.write_turns import WriteTurns

logger = logging.getLogger(__name__)


def open_postgres(
    url: URL, settings: Settings, *, read_only: bool, turns: WriteTurns
) -> AsyncEngine:
    """Return an engine on PostgreSQL through psycopg 3 (no connection is made yet).

    Args:
        url: The database URL.
        settings: The instance's settings (the data directory is still prepared for a server).
        read_only: Every transaction is read-only (``default_transaction_read_only``).
        turns: Times the engine's write turns.

    Returns:
        The engine.

    Raises:
        StartupError: Another PostgreSQL driver is named, or Supabase's pooler in transaction mode.
    """
    if url.drivername != POSTGRES_DRIVER:
        message = (
            f"Unsupported PostgreSQL driver {url.drivername!r}: ExactDocs uses psycopg 3, "
            "write the URL as postgresql+psycopg://... (or postgresql://...)."
        )
        raise StartupError(message)
    _check_supabase(url)
    if not read_only:
        prepare_directory(settings.data_dir)  # git's work folders and known_hosts live there
    options = "-c default_transaction_read_only=on" if read_only else None
    engine = create_async_engine(
        url,
        pool_pre_ping=True,  # a server restart or a pooler leaves dead connections behind
        connect_args={"options": options} if options else {},
    )
    turns.listen(engine, take=take_postgres_turn, other=begin_postgres)
    return engine


def _check_supabase(url: URL) -> None:
    """Refuse Supabase's transaction-mode pooler; warn when its connection may be unencrypted.

    In transaction mode a pooler hands each transaction to any server connection: psycopg's
    prepared statements, the advisory locks of the executor slots and DBOS's ``LISTEN`` all need
    the same session from one statement to the next. Only the URL is read; nothing connects.

    Hosts and ports are read as libpq reads them: the query's ``host`` and ``port`` win over the
    URL's own, a host list is checked host by host, and a trailing dot or capitals change
    nothing. A Supabase pooler named by its IP address (an IPv6 literal on 6543, say) cannot be
    recognised: that is the one form this check lets through.

    Args:
        url: The database URL.

    Raises:
        StartupError: The URL names Supabase's pooler in transaction mode (port 6543).
    """
    supabase = [
        (host, port) for host, port in _hosts_and_ports(url) if host.endswith(SUPABASE_HOSTS)
    ]
    for host, port in supabase:
        if port == str(SUPABASE_TRANSACTION_PORT):
            message = (
                f"EXACTDOCS_DATABASE_URL names Supabase's connection pooler in transaction mode "
                f"({host}:{SUPABASE_TRANSACTION_PORT}), which ExactDocs cannot use: its jobs and "
                "prepared statements need a session. Use the session pooler (the same host, port "
                "5432) or the direct connection (db.<project-ref>.supabase.co, port 5432; IPv6 "
                "only unless the project has the IPv4 add-on), with ?sslmode=require."
            )
            raise StartupError(message)
    sslmode = _query_value(url, "sslmode") or os.environ.get("PGSSLMODE")
    if supabase and sslmode not in SECURE_SSLMODES:
        logger.warning(
            "EXACTDOCS_DATABASE_URL names Supabase (%s) without sslmode=require: the connection "
            "may not be encrypted. Add ?sslmode=require (or verify-full with Supabase's CA), or "
            "set PGSSLMODE.",
            supabase[0][0],
        )


def _query_value(url: URL, name: str) -> str | None:
    """Return a query parameter of the URL (the last one, if it is repeated).

    Args:
        url: The database URL.
        name: The parameter.

    Returns:
        Its value, or ``None``.
    """
    value = url.query.get(name)
    if isinstance(value, tuple):
        return value[-1] if value else None
    return value


def _hosts_and_ports(url: URL) -> list[tuple[str, str]]:
    """List the hosts the URL connects to, each with its port, as libpq would read them.

    Args:
        url: The database URL.

    Returns:
        Each host (lowercase, without a trailing dot) and its port (``5432`` when none is given).
    """
    hosts = (_query_value(url, "host") or url.host or "").split(",")
    ports = (_query_value(url, "port") or (str(url.port) if url.port else "")).split(",")
    if len(ports) == 1:  # one port for every host
        ports *= len(hosts)
    return [
        (host.strip().lower().rstrip("."), (port.strip() or "5432"))
        for host, port in zip(hosts, ports, strict=False)
    ]


def begin_postgres(_: Connection) -> None:
    """Begin a transaction that does not ask for the write turn: psycopg begins it itself.

    Args:
        _: The connection whose transaction begins (unused).
    """


def take_postgres_turn(connection: Connection) -> None:
    """Make a ``begin_immediate`` transaction take turns with the others that ask for it.

    SQLite has one writer at a time and the adapters rely on ``BEGIN IMMEDIATE`` to make a
    read-then-write atomic (the first admin, a manifest's activation). On PostgreSQL the same
    transactions take one transaction-level advisory lock, released at commit or rollback, so
    they keep that guarantee across every process using the database. A turn waits at most
    ``WRITE_LOCK_TIMEOUT_MS``, as SQLite waits ``BUSY_TIMEOUT_MS``, then fails with
    ``WriteTurnTimeoutError``. The price is SQLite's too: one writing transaction at a time,
    whatever the number of processes.

    Args:
        connection: The connection whose transaction begins.

    Raises:
        WriteTurnTimeoutError: Another transaction kept the turn past ``WRITE_LOCK_TIMEOUT_MS``.
        OperationalError: The lock failed for another reason.
    """
    connection.exec_driver_sql(f"SET LOCAL lock_timeout = {WRITE_LOCK_TIMEOUT_MS}")
    try:
        connection.exec_driver_sql(f"SELECT pg_advisory_xact_lock({WRITE_LOCK})")
    except OperationalError as error:
        if getattr(error.orig, "sqlstate", None) != LOCK_NOT_AVAILABLE:
            raise
        message = (
            f"Another ExactDocs process kept the database's write turn for over "
            f"{WRITE_LOCK_TIMEOUT_MS // 1000} s; try again."
        )
        raise WriteTurnTimeoutError(message) from error
    connection.exec_driver_sql("SET LOCAL lock_timeout = DEFAULT")
