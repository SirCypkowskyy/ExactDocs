"""The application database and the files beside it.

Drivers, locks, migrations, the work folders of each process, the write-turn metrics and the
move from SQLite to PostgreSQL.
"""

import errno
import sqlite3
from collections.abc import Mapping
from pathlib import Path
from types import MappingProxyType
from typing import Final

from exactdocs.bootstrap.secrets.constants import (
    AI_KEYS_PURPOSE,
    CREDENTIALS_KEY_PURPOSE,
    GITHUB_APP_PURPOSE,
    SIGN_IN_TOKENS_PURPOSE,
    WEBHOOK_SECRETS_PURPOSE,
)

PROCESS_WORK_PREFIX: Final[str] = "process-"
"""On PostgreSQL each process keeps its fetch folders under `work/process-*` (``workdirs.py``)."""
CLAIM_TRIES: Final[int] = 100
"""How often a process tries to create and lock its work folder while sweeps race it."""
CLAIM_PAUSE_SECONDS: Final[float] = 0.01
"""The pause between two tries."""
PROCESS_WORK_OWNER: Final[str] = ".owner"
"""The file in a process folder its process keeps locked (``flock``) for as long as it lives."""
MIGRATIONS: Final[Path] = Path(__file__).parent.parent / "migrations"
"""Folder of the Alembic revisions that build the database."""
BUSY_TIMEOUT_MS: Final[int] = 30_000
"""How long SQLite waits for a lock held by another connection before it gives up: as long as a
write turn on PostgreSQL (``WRITE_LOCK_TIMEOUT_MS``). 5 s was too short on a busy machine (#672)."""
SPEND_LEDGER_TABLES: Final[frozenset[str]] = frozenset(
    {
        "retrieval_ai_spend",
        "retrieval_ai_spend_replays",
    }
)
"""The only tables a ``serve --stdio`` process may write: the AI spend ledger and its replay
tokens (#274). Its ledger connection's authorizer refuses a write to any other on SQLite."""
SQLITE_READ_ACTIONS: Final[frozenset[int]] = frozenset(
    {
        sqlite3.SQLITE_READ,
        sqlite3.SQLITE_SELECT,
        sqlite3.SQLITE_FUNCTION,
        sqlite3.SQLITE_RECURSIVE,
        sqlite3.SQLITE_TRANSACTION,
        sqlite3.SQLITE_SAVEPOINT,
    }
)
"""Authorizer actions the spend ledger's SQLite connection may take anywhere: they write nothing."""
SQLITE_WRITE_ACTIONS: Final[frozenset[int]] = frozenset(
    {
        sqlite3.SQLITE_INSERT,
        sqlite3.SQLITE_UPDATE,
        sqlite3.SQLITE_DELETE,
    }
)
"""Authorizer actions it may take on ``SPEND_LEDGER_TABLES`` only."""
SQLITE_READ_PRAGMAS: Final[frozenset[str]] = frozenset(
    {
        "busy_timeout",
        "data_version",
        "foreign_keys",
        "journal_mode",
        "query_only",
        "read_uncommitted",
        "schema_version",
        "user_version",
    }
)
"""PRAGMAs the spend ledger's SQLite connection may read (with no argument, so nothing is set).
Any other is refused, including ``incremental_vacuum`` and ``wal_checkpoint``, which change the
file even with no argument. The ledger itself issues none: ``busy_timeout`` is set before the
authorizer is installed."""
MIN_SQLITE: Final[tuple[int, ...]] = (3, 35)
"""Search uses `WITH ... AS MATERIALIZED`"""
POSTGRES_DRIVER: Final[str] = "postgresql+psycopg"
"""The one PostgreSQL driver: psycopg 3, async. DBOS already depends on it."""
POSTGRES_DRIVERS: Final[frozenset[str]] = frozenset({"postgresql", POSTGRES_DRIVER})
"""How `EXACTDOCS_DATABASE_URL` may name PostgreSQL; both mean psycopg 3."""
LIBSQL_SCHEME: Final[str] = "libsql"
"""How `EXACTDOCS_DATABASE_URL` names a libSQL server (#474): ``libsql://host[:port]``."""
LIBSQL_DRIVER: Final[str] = "sqlite+libsql"
"""The SQLAlchemy dialect a libSQL server's URL becomes: SQLite's, over ``turso-serverless``."""
LIBSQL_DIALECT_MODULE: Final[str] = "exactdocs.bootstrap.storage.libsql"
"""Where that dialect lives; SQLAlchemy imports it only when an engine names it."""
LIBSQL_DIALECT_CLASS: Final[str] = "LibsqlDialect"
"""The dialect's class in ``LIBSQL_DIALECT_MODULE``."""
LIBSQL_DIALECT_NAME: Final[str] = "sqlite.libsql"
"""The name SQLAlchemy's registry knows the dialect by (``LIBSQL_DRIVER``, with a dot)."""
LIBSQL_DIALECT_DRIVER: Final[str] = "libsql"
"""The dialect's ``driver``: how an engine on a libSQL server is told from one on a file."""
LIBSQL_DRIVER_MODULE: Final[str] = "turso_serverless"
"""Turso's DB-API driver for a libSQL server over HTTP (the ``libsql-database`` extra)."""
LIBSQL_TOKEN_KEY: Final[str] = "authToken"  # ruff: ignore[hardcoded-password-string] (a name)
"""The URL's query key that carries the server's token, as Turso spells it."""
LIBSQL_TLS_KEY: Final[str] = "tls"
"""The URL's query key that turns TLS off (``tls=0``: plain HTTP, for a server on loopback)."""
LIBSQL_CHUNK_ROWS: Final[int] = 64
"""Rows a cursor hands the event loop at a time (aiosqlite's ``iter_chunk_size``)."""
LIBSQL_EXPIRED: Final[str] = "stream has expired"
"""What the server answers when it dropped a connection's stream for inactivity (sqld: 10 s)."""
LIBSQL_CLIENT_FUNCTIONS: Final[frozenset[str]] = frozenset({"regexp", "floor"})
"""Functions SQLAlchemy's SQLite dialect registers on every connection: a server cannot call
back into this process, so they are accepted and not registered (libSQL has ``floor``; ExactDocs
never uses ``REGEXP``)."""
SUPABASE_HOSTS: Final[tuple[str, ...]] = (".supabase.co", ".supabase.com")
"""Host suffixes of Supabase's databases and poolers (``db.<ref>.supabase.co``,
``aws-0-<region>.pooler.supabase.com``)."""
SUPABASE_TRANSACTION_PORT: Final[int] = 6543
"""The port of Supabase's poolers in transaction mode (Supavisor's and the dedicated PgBouncer's),
which ExactDocs refuses: the session pooler and direct connections listen on 5432."""
SESSION_PROBE: Final[str] = "exactdocs.session_probe"
"""The session-level setting the start-up probe writes in one transaction and reads back in the
next (#279): lost in between, the connection is a transaction-mode pooler's, not a session."""
SECURE_SSLMODES: Final[frozenset[str]] = frozenset({"require", "verify-ca", "verify-full"})
"""``sslmode`` values that never fall back to an unencrypted connection."""
MIN_POSTGRES: Final[int] = 140000
"""`server_version_num` of PostgreSQL 14, the oldest supported (generated columns, `FORCE`)."""
WRITE_LOCK: Final[int] = 0x45584443_00000001
"""PostgreSQL advisory lock taken by a writing transaction that asks for ``begin_immediate``:
those transactions take turns, as SQLite's ``BEGIN IMMEDIATE`` makes them."""
WRITE_LOCK_TIMEOUT_MS: Final[int] = 30_000
"""How long a ``begin_immediate`` transaction on PostgreSQL waits for its turn (``WRITE_LOCK``)
before it fails with ``WriteTurnTimeoutError``; SQLite's own wait is ``BUSY_TIMEOUT_MS``."""
LOCK_NOT_AVAILABLE: Final[str] = "55P03"
"""PostgreSQL's SQLSTATE for a lock wait that hit ``lock_timeout``."""
MIGRATION_LOCK: Final[int] = 0x45584443_00000002
"""PostgreSQL advisory lock held while the schema is migrated: processes starting together
migrate one after the other."""
INSTANCE_LOCK_SUFFIX: Final[str] = "-instance.lock"
"""Suffix of the file next to a SQLite database (``exactdocs.db-instance.lock``) that every process
using the database keeps locked, shared (``flock``), for as long as it runs: the server, the stdio
MCP server and the local commands. ``exactdocs move-to-postgresql`` takes it exclusively, so it
refuses while any of them runs and none of them starts while it copies (#698)."""
INSTANCE_LOCK_MODE: Final[int] = 0o644
"""Mode of a new instance lock file: it holds nothing, and every user's process must open it."""
READ_ONLY_ERRNOS: Final[frozenset[int]] = frozenset({errno.EACCES, errno.EPERM, errno.EROFS})
"""Failures to open the instance lock file for writing after which it is opened read-only."""
MIGRATION_TURN_SUFFIX: Final[str] = "-migration.lock"
"""Suffix of the file next to a SQLite database (``exactdocs.db-migration.lock``) that a process
keeps locked (``flock``) while it migrates: processes starting together migrate one after the
other, however long each takes (#320). It stays, naming only the current holder (pid and host,
for the waiters' log line); the kernel drops the lock of a process that dies."""
MIGRATION_TURN_POLL_SECONDS: Final[float] = 0.05
"""How often a SQLite process waiting for another one's migration tries the lock again."""
MIGRATION_TURN_NOTICE_SECONDS: Final[float] = 5.0
"""After this long waiting for another process's migration, the wait is first logged."""
MIGRATION_TURN_REPEAT_SECONDS: Final[float] = 60.0
"""While the wait for another process's migration goes on, it is logged again this often, so a
start stuck behind a hung migration stays visible in the logs."""
COLLATED_PREFIXES: Final[tuple[str, ...]] = (
    "catalog_",
    "identity_",
    "ingestion_",
    "retrieval_",
    "usage_",
)
"""Tables whose text columns get the "C" collation on PostgreSQL, so text compares and sorts by
code point, as SQLite's BINARY collation does, whatever the database's locale."""
MOVE_BATCH_ROWS: Final[int] = 500
"""A move to PostgreSQL inserts at most this many rows of a table per statement."""
MOVE_BATCH_BYTES: Final[int] = 16 * 2**20
"""... and stops a batch earlier once its text and BLOB values add up to this many bytes (images
and article texts are large)."""
MOVE_SKIPPED_TABLES: Final[tuple[str, ...]] = (
    "alembic_version",
    "retrieval_search",
    "retrieval_search_format",
)
"""Tables a move never copies: the schema revision comes from migrating the target, and the search
index (FTS5 on SQLite, its own table on PostgreSQL) is rebuilt from the chunks in the target's
format. FTS5's shadow tables (``retrieval_search_*``), a dead rebuild's ``retrieval_search_next``,
SQLite's own ``sqlite_*`` and the vector tables (``retrieval_vec_<id>``, copied apart) are skipped
by their prefixes."""
MOVE_SKIPPED_PREFIXES: Final[tuple[str, ...]] = ("sqlite_", "retrieval_search_", "retrieval_vec_")
"""Name prefixes of the SQLite tables a move never copies as rows (see ``MOVE_SKIPPED_TABLES``)."""
MOVE_TARGET_PREFIXES: Final[tuple[str, ...]] = (*COLLATED_PREFIXES, "bootstrap_")
"""Name prefixes of ExactDocs' tables on PostgreSQL, which a move copies into and finds there in a
database that is not empty (#821: ``bootstrap_release_check`` is not collated, and is copied too).
Other tables in the schema, such as PostGIS's ``spatial_ref_sys``, are not ExactDocs'."""
MOVE_SEALED_COLUMNS: Final[tuple[tuple[str, str, bytes], ...]] = (
    ("ingestion_library_credentials", "sealed", CREDENTIALS_KEY_PURPOSE),
    ("ingestion_webhooks", "sealed", WEBHOOK_SECRETS_PURPOSE),
    ("ingestion_github_apps", "sealed", GITHUB_APP_PURPOSE),
    ("retrieval_ai_providers", "sealed_key", AI_KEYS_PURPOSE),
    ("identity_external_identities", "sealed_tokens", SIGN_IN_TOKENS_PURPOSE),
)
"""Every column that holds text sealed with the instance's secret key, and the key's purpose: a
move checks that the key it will tell the operator to use opens each of them."""
MOVE_COLUMN_TYPES: Final[frozenset[str]] = frozenset(
    {
        "bigint",
        "boolean",
        "bytea",
        "character varying",
        "integer",
        "smallint",
        "text",
    }
)
"""PostgreSQL column types a move knows how to fill from SQLite's values; any other stops it
before anything is written (a revision added a type this code was not taught)."""
MOVE_INTEGER_LIMITS: Final[Mapping[str, int]] = MappingProxyType(
    {
        "bigint": 2**63,
        "integer": 2**31,
        "smallint": 2**15,
    }
)
"""The integer types of ``MOVE_COLUMN_TYPES`` and their bound: a value ``v`` fits when
``-bound <= v < bound``. A column of one of them may own a sequence."""
MOVE_FOREIGN_KEY_ORPHANS_SHOWN: Final[int] = 5
"""A move refused for rows whose parent is gone names this many of them."""
WRITE_TURN_SCOPE: Final[str] = "exactdocs.database"
"""OpenTelemetry instrumentation scope of the write-turn spans and metrics (#700)."""
WRITE_TURN_SPAN: Final[str] = "database.write_turn"
"""The span of one writing transaction's turn: from asking for it to its commit or rollback."""
WRITE_TURN_WAIT_METRIC: Final[str] = "exactdocs.write_turn.wait"
"""Histogram of how long a writing transaction waited for the write turn (``BEGIN IMMEDIATE`` on
SQLite, ``WRITE_LOCK`` on PostgreSQL); also the span attribute holding that wait, in seconds."""
WRITE_TURN_HOLD_METRIC: Final[str] = "exactdocs.write_turn.hold"
"""Histogram of how long a writing transaction held the write turn, from taking it to asking for
its commit or rollback; also the span attribute holding that time, in seconds."""
DB_SYSTEM_ATTRIBUTE: Final[str] = "db.system.name"
"""The attribute naming the database (``sqlite``, ``postgresql``: semantic conventions)."""
WRITE_TURN_BUCKETS: Final[tuple[float, ...]] = (
    0.001, 0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10, 30,
)  # fmt: skip
"""Bucket bounds of the write-turn histograms, in seconds: up to the 30 s a turn may wait."""
