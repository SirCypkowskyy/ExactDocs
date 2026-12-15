"""Constants of ``exactdocs.bootstrap``: every fixed value its modules share.

Each is ``Final`` and documented; see docs/architecture/conventions.md.
"""

import errno
import re
import sqlite3
from collections.abc import Mapping
from pathlib import Path
from types import MappingProxyType
from typing import Final

from exactdocs.bootstrap.indexes.kinds import IndexBackendKind
from exactdocs.catalog.models import ManifestState
from exactdocs.retrieval.errors import IndexBackendUnavailableError
from exactdocs.retrieval.models import ManifestStatus
from exactdocs_kernel import (
    BusyError,
    ConflictError,
    DomainError,
    ForbiddenError,
    NotFoundError,
    RateLimitedError,
    UnauthenticatedError,
    ValidationError,
)

# ---------------------------------------------------------------- cli
DEFAULT_TOKEN_DAYS: Final[int] = 90
"""Lifetime of an API token created on the command line when ``--days`` is not given."""
LOCAL_COMMANDS: Final[frozenset[str]] = frozenset(
    {
        "serve",
        "reindex",
        "backup",
        "restore",
        "move-to-postgresql",
        "admin create",
        "admin reset-password",
        "user create",
        "user disable",
        "user enable",
        "user reset-password",
        "ai check",
        "ai estimate",
        # The mode rules need an operator's session over REST, like the accounts (#731).
        "ai modes list",
        "ai modes allow",
        "ai modes reset",
        "index check",
        "index rebuild",
        "models pull",
    }
)
"""CLI commands that work on the local data directory instead of calling a server."""

# ---------------------------------------------------------------- cli.library
POLL_SECONDS: Final[float] = 1.0
"""How often ``--wait`` asks the server how a job is doing."""
SYNC_FAILED_STATUS: Final[int] = 422
"""HTTP status of a sync whose remote could not be read (``repo_unreachable``, ``auth_failed``...).
"""
CONFLICT_STATUS: Final[int] = 409
"""HTTP status of a sync that could queue nothing, e.g. while an import is running."""
TAG_MOVED: Final[str] = "tag_moved"
"""A sync's code for a tag that names another commit now."""
PAGE: Final[int] = 200
"""The largest page the API serves."""
MAX_REFS_SHOWN: Final[int] = 5
"""Refs listed per library in the CLI's tables; the rest are counted."""
WAIT_SECONDS: Final[float] = 600.0
"""How long --wait follows a job before it leaves it to the server."""
POLL_RETRIES: Final[int] = 3
"""Consecutive failed polls (timeouts, 5xx) before the wait gives up."""
MAX_SECRET_BYTES: Final[int] = 64 * 1024
"""A private key is about 3 KB."""
MAX_SOURCES_BYTES: Final[int] = 1024 * 1024
"""The largest sources file the CLI reads; a few hundred libraries take far less."""
SOURCES_EXPORT_HEADER: Final[str] = (
    "# yaml-language-server: $schema=https://raw.githubusercontent.com/SirCypkowskyy/ExactDocs/"
    "main/docs/schemas/exactdocs.sources.schema.json\n"
    "# Written by `exactdocs sources export`: the libraries this instance has, every setting a\n"
    "# sources file manages, and only the manual versions (the scheduled check brings the auto\n"
    "# ones back). It holds no credential.\n"
)
"""The comment lines ``sources export`` starts a file with: the schema modeline, then what it is."""
PRIVATE_NOTE: Final[str] = (
    "is private: add it in the UI with its credential, under this URL and ID, before "
    "`exactdocs sources apply`; this file holds no credential"
)
"""What ``sources export`` writes above a private library's entry, after its ID."""
UNFINISHED_IMPORTS: Final[Mapping[str, object]] = MappingProxyType(
    {"state": ["queued", "running"], "kind": ["import"], "origin": ["manual"], "limit": 20}
)
"""The query of a library's jobs that finds the imports ``sources export`` cannot see yet."""
YAML_12_PLAIN_SCALAR: Final[re.Pattern[str]] = re.compile(
    r"[-+]?(?:[0-9]+|0o[0-7]+|0x[0-9a-fA-F]+"
    r"|(?:\.[0-9]+|[0-9]+(?:\.[0-9]*)?)(?:[eE][-+]?[0-9]+)?|\.(?:inf|Inf|INF))"
    r"|\.(?:nan|NaN|NAN)|null|Null|NULL|~|true|True|TRUE|false|False|FALSE"
)
"""Plain text the YAML 1.2 core schema reads as a number, a boolean or null (``1e3``, ``0o17``).

PyYAML follows YAML 1.1 and leaves some of them plain; ``sources export`` quotes them all.
"""
EXIT_INTERRUPTED: Final[int] = 130
"""Exit status after Ctrl+C (128 + SIGINT), as shells report it."""
LIBRARY_ID: Final[re.Pattern[str]] = re.compile(
    r"^/[^/]+/[^/]"
)  # ctx7's check: /owner/repo, optionally /ref or @ref
"""Ctx7's check: /owner/repo, optionally /ref or @ref."""

# ---------------------------------------------------------------- client
URL_VARIABLE: Final[str] = "EXACTDOCS_URL"
"""Environment variable with the server's URL for the CLI client."""
TOKEN_VARIABLE: Final[str] = "EXACTDOCS_TOKEN"  # ruff: ignore[hardcoded-password-string] (a name)
"""Environment variable with the API token for the CLI client."""
CONFIG_FILE_VARIABLE: Final[str] = "EXACTDOCS_CLIENT_CONFIG"
"""Environment variable that points the CLI client at another credentials file (it was
``EXACTDOCS_CONFIG_FILE`` before that became the server's TOML configuration file, #241).
"""
OUTBOUND_OVERRIDES: Final[Mapping[str, str]] = MappingProxyType(
    {
        "http_proxy": "EXACTDOCS_HTTP_PROXY",
        "https_proxy": "EXACTDOCS_HTTPS_PROXY",
        "no_proxy": "EXACTDOCS_NO_PROXY",
        "ca_bundle": "EXACTDOCS_CA_BUNDLE",
    }
)
"""The ``EXACTDOCS_`` variables that replace the standard outbound ones (#538), by the setting
they fill: the server reads them as settings, the CLI's client from its environment."""
DEFAULT_PORTS: Final[dict[str, int]] = {"http": 80, "https": 443}
"""The port each URL scheme implies, so ``https://x`` and ``https://x:443`` are one server."""
MAX_TOKEN_NAME_LENGTH: Final[int] = (
    64  # the server's limit, so a long hostname is cut instead of refused
)
"""The server's limit, so a long hostname is cut instead of refused."""
TIMEOUT_SECONDS: Final[float] = 15.0
"""How long the CLI client waits for one HTTP answer."""
SOURCES_SECONDS_PER_LIBRARY: Final[float] = 15.0
"""What ``sources plan|apply`` add to ``TIMEOUT_SECONDS`` per declared library (#422).

The server works through the file library by library (resolving refs, creating, queueing) and
answers once at the end; about 1.5 s per new library was measured, and one git call on the server
may take up to 15 s. A file with 300 libraries may so take up to about 75 minutes.
"""
FRIENDLY: Final[dict[str, str]] = {
    "invalid_credentials": "wrong username or password",
    "unauthenticated": "the server did not accept the token (invalid, expired or revoked); "
    "run `exactdocs login` again",
    "setup_required": "that instance has no admin account yet; "
    "run `exactdocs admin create` on the server first",
    "too_many_tokens": "this account holds the most API tokens it may; "
    "revoke one in the web UI or log in with --token",
    "not_found": "the server has no such endpoint; is that URL an ExactDocs instance "
    "of a compatible version?",
    "rate_limited": "too many failed sign-ins from here or for this username; "
    "wait a little and try again",
    "preview_busy": "the server is running as many previews as it allows; try again",
}
"""What the API's `error` codes mean to a person at a terminal. Anything else shows the server's own
`detail`, which is already a sentence.
"""

# ---------------------------------------------------------------- container
WORK_DIR: Final[str] = "work"
"""Under the data dir: one folder per running git fetch."""
PROCESS_WORK_PREFIX: Final[str] = "process-"
"""On PostgreSQL each process keeps its fetch folders under `work/process-*` (``workdirs.py``)."""
CLAIM_TRIES: Final[int] = 100
"""How often a process tries to create and lock its work folder while sweeps race it."""
CLAIM_PAUSE_SECONDS: Final[float] = 0.01
"""The pause between two tries."""
PROCESS_WORK_OWNER: Final[str] = ".owner"
"""The file in a process folder its process keeps locked (``flock``) for as long as it lives."""
KNOWN_HOSTS_FILE: Final[str] = "known_hosts"
"""Under the data dir: SSH host keys, the big three pre-seeded."""
SHUTDOWN_GRACE_SECONDS: Final[int] = 30
"""On PostgreSQL, how long `serve` lets open connections finish when it stops (uvicorn's
`timeout_graceful_shutdown`), so a process that lost its executor slot is gone soon."""
EXECUTOR_PREFIX: Final[str] = "exactdocs-"
"""On PostgreSQL each server process runs DBOS as ``exactdocs-<slot>`` (``executors.py``)."""
EXECUTOR_LOCKS: Final[int] = 0x45584443
"""First key of the two-key PostgreSQL advisory locks that hold the executor slots (the second is
the slot); two-key locks never collide with the one-key locks of ``WRITE_LOCK`` and the others."""
SLOT_KEEPALIVES: Final[dict[str, int]] = {
    "keepalives": 1,
    "keepalives_idle": 30,
    "keepalives_interval": 10,
    "keepalives_count": 3,
    "tcp_user_timeout": 10_000,
}
"""libpq TCP keepalives of the connection that holds a process's executor slot: it idles for the
process's whole life, and a NAT or load balancer would otherwise drop it unnoticed. The user
timeout (ms) ends a check whose packets a vanished host never acknowledges."""
MAX_EXECUTORS: Final[int] = 1024
"""Slots tried before a process gives up: more server processes on one database than that is a
mistake, not a deployment."""
JOBS_FILE: Final[str] = (
    "jobs.sqlite"  # under the data dir: DBOS's workflows, the durable steps of jobs
)
"""Under the data dir: DBOS's workflows, the durable steps of jobs."""

# ---------------------------------------------------------------- backup
BACKUP_FORMAT: Final[int] = 1
"""Layout of a backup archive; a restore refuses any other (a newer ExactDocs made it)."""
MANIFEST_MEMBER: Final[str] = "manifest.json"
"""Archive member describing the backup: format, version, schema revision, file checksums."""
DATABASE_MEMBER: Final[str] = "exactdocs.db"
"""Archive member holding the database snapshot, wherever the database file lives."""
PRIVATE_FILE_MODE: Final[int] = 0o600
"""Mode of an archive and of every restored file: they hold account hashes and tokens' hashes."""
COPY_CHUNK_BYTES: Final[int] = 1024 * 1024
"""How much of a file is hashed or copied at a time."""
MAX_MANIFEST_BYTES: Final[int] = 64 * 1024
"""A manifest is a few hundred bytes; a larger one is not read (it would be loaded whole)."""
RESTORE_FREE_MARGIN_BYTES: Final[int] = 64 * 1024 * 1024
"""Room a restore leaves free on each filesystem it writes to, beyond the files themselves."""
STALE_STAGING_SECONDS: Final[float] = 24 * 3600
"""A backup's staging folder this old was left by a backup that was killed: it is removed."""
STAGING_PREFIX: Final[str] = ".exactdocs-backup-"
"""Name prefix of a backup's staging folder (next to the archive, or in the data dir for `-`)."""

# ---------------------------------------------------------------- database
MIGRATIONS: Final[Path] = Path(__file__).parent / "migrations"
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

# ---------------------------------------------------------------- http
WEB_DIST: Final[Path] = Path(__file__).parent.parent / "_web"
"""Built web UI, copied into the package by CI / the Docker build (see web/README.md)."""
MCP_PATH: Final[str] = "/mcp"
"""Where the HTTP app serves MCP."""
_UNSAFE_METHODS: Final[frozenset[str]] = frozenset({"POST", "PUT", "PATCH", "DELETE"})
"""Methods that change state, so a browser request with them must come from a trusted origin."""

# ---------------------------------------------------------------- probes
LIVENESS_PATH: Final[str] = "/healthz"
"""Liveness probe: 200 while the process answers, whatever the database does."""
HEALTH_ALIAS_PATH: Final[str] = "/api/health"
"""The liveness probe's older path, kept for existing clients."""
READINESS_PATH: Final[str] = "/readyz"
"""Readiness probe: 200 when the database answers, 503 otherwise."""
PROBE_PATHS: Final[frozenset[str]] = frozenset({LIVENESS_PATH, HEALTH_ALIAS_PATH, READINESS_PATH})
"""Paths orchestrators poll: never traced or metered."""
PROBE_METHODS: Final[frozenset[str]] = frozenset({"GET", "HEAD"})
"""Methods the probes answer; only these skip the Host check, and only on ``PROBE_PATHS``."""
READINESS_TIMEOUT_SECONDS: Final[float] = 2.0
"""How long readiness waits for the database before it reports it unreachable."""
READINESS_UNREACHABLE: Final[str] = "the database is unreachable"
"""Readiness' reason when the database does not answer, or not within its budget."""
PROBE_SETTLE_SECONDS: Final[float] = 2.0
"""How long a stopping app waits for a probe's database check before it cancels it, and again
after: at most twice this in all, then the check and its connection are abandoned."""
LIVENESS_DATABASE_SECONDS: Final[float] = 0.3
"""How long liveness waits for the database's details: it must answer fast whatever the database
does (Kubernetes' default probe timeout is 1 s), so after this it answers without them.
"""
UNTRUSTED_HOST: Final[str] = "untrusted_host"
"""Request state key set on a probe request whose ``Host`` is not trusted: it gets no details."""
HOST_TRUSTED: Final[str] = "exactdocs.host_trusted"
"""ASGI scope key the Host check's probe sets when Starlette's own check accepts the Host."""

# ---------------------------------------------------------------- mcp
RESOURCE_NOT_FOUND: Final[int] = -32002
"""JSON-RPC error code MCP uses for a resource that does not exist."""

# ---------------------------------------------------------------- tool_arguments
LIBRARY_ARGUMENTS: Final[frozenset[str]] = frozenset({"library", "libraryId"})
"""Tool arguments that name a library: a name given there is resolved to the library's ID."""
VERSIONED_ID: Final[re.Pattern[str]] = re.compile(r"(/[^/]+/[^/]+)/(.+)")
"""A library ID with its version after it, context7's ``/owner/repo/v1.2.0``."""
WHOLE_NUMBER: Final[re.Pattern[str]] = re.compile(r"\s*[+-]?\d{1,18}\s*")
"""A number sent as text (``"10"``): read as one before it is clamped."""
NOTES: Final[str] = "notes"
"""Key of the notes a lenient call adds to a tool's structured result."""
NOTES_SCHEMA: Final[Mapping[str, object]] = MappingProxyType(
    {
        "description": (
            "What the server changed in the call's arguments before answering: a number clamped "
            "to its range, a library name resolved to its ID, a ref read as the one imported "
            "version it names but for a leading v. Absent when nothing was changed."
        ),
        "items": {"type": "string"},
        "type": "array",
    }
)
"""The ``notes`` property every structured tool result may carry (#573)."""

# ---------------------------------------------------------------- mcp_config
CLIENTS: Final[tuple[str, ...]] = ("claude", "claude-desktop", "cursor", "vscode", "codex")
"""MCP clients ``exactdocs mcp-config`` writes a configuration for."""
SKILL_PATH: Final[Path] = Path(__file__).parent / "skill" / "SKILL.md"
"""The agent skill the server ships and serves as an MCP resource."""
APP_RENDERER_URI: Final[str] = "ui://exactdocs/renderer.html"
"""The MCP Apps UI resource of ``view_article`` and ``view_search``: Prefab's renderer, bundled
into one page, so a host loads nothing from a third party (FastMCP's own ``app=True`` renderer
loads Prefab from a CDN)."""
NAME: Final[str] = "exactdocs"
"""Name of the server in MCP client configurations."""
STDIO: Final[dict[str, str | list[str]]] = {
    "command": "uvx",
    "args": ["exactdocs", "serve", "--stdio"],
}
"""How an MCP client starts the server over stdio."""
PLACEHOLDER: Final[str] = "<your-exactdocs-token>"
"""For clients that cannot expand environment variables."""

# ---------------------------------------------------------------- rest
V1_PREFIX: Final[str] = "/api/v1"
"""Path prefix of version 1 of the REST API."""
OPENAPI_PATH: Final[str] = f"{V1_PREFIX}/openapi.json"
"""Where the OpenAPI document of ``/api/v1`` is served."""
_STATUS_BY_ERROR: Final[dict[type[DomainError], int]] = {
    UnauthenticatedError: 401,
    ForbiddenError: 403,
    NotFoundError: 404,
    ConflictError: 409,
    BusyError: 429,
    ValidationError: 422,
    RateLimitedError: 429,
    IndexBackendUnavailableError: 503,
}
"""HTTP status of each kernel error class (and of an external index backend that does not answer:
503); any other domain error is a 400."""
SETUP_EXEMPT: Final[frozenset[tuple[str, ...]]] = frozenset(
    {("POST", f"{V1_PREFIX}/setup"), ("GET", f"{V1_PREFIX}/session"), ("GET", OPENAPI_PATH)}
)
"""(method, path) pairs that stay reachable before the first admin exists: `POST /setup` is the way
out of that state, and `GET /session` is how the UI learns that it is in it.
"""

# ---------------------------------------------------------------- secrets.box
KEY_FILE: Final[str] = "secret.key"
"""File in the data directory that holds the generated secret key."""
MIN_SECRET_KEY_LENGTH: Final[int] = 32
"""Shortest ``EXACTDOCS_SECRET_KEY`` accepted, in characters."""
CREDENTIALS_KEY_PURPOSE: Final[bytes] = b"exactdocs credentials v1"
"""HKDF context (``purpose``) of the key that seals ingestion's repository credentials.

Each use of the secret box has its own context, so its key serves nothing else; never change this
one: every stored credential is sealed with the key derived from it.
"""
AI_KEYS_PURPOSE: Final[bytes] = b"exactdocs ai provider keys v1"
"""HKDF context (``purpose``) of the key that seals the AI provider keys stored over the REST API.

Its own context: a provider key never opens with the credentials' key, nor the reverse. Never
change it: every stored provider key is sealed with the key derived from it.
"""
SIGN_IN_TOKENS_PURPOSE: Final[bytes] = b"exactdocs sign-in tokens v1"
"""HKDF context (``purpose``) of the key that seals the refresh tokens of external identities.

Its own context: a refresh token never opens with another use's key, nor the reverse. Never change
it: every stored refresh token is sealed with the key derived from it (changing it ends the access
of every external account at its next revalidation, until it signs in again).
"""
SIGN_IN_STOP_SECONDS: Final[float] = 5.0
"""How long stopping the server waits for a revalidation pass to stop once cancelled."""
WEBHOOK_SECRETS_PURPOSE: Final[bytes] = b"exactdocs webhook secrets v1"
"""HKDF context (``purpose``) of the key that seals the libraries' push webhook secrets.

Its own context: a webhook secret never opens with the credentials' key, nor the reverse. Never
change it: every stored webhook secret is sealed with the key derived from it.
"""
AGENT_CACHE_PURPOSE: Final[bytes] = b"exactdocs agentic cache v1"
"""HKDF context of the key of the HMACs that hash the questions in the agentic answer cache.

Its own context, as HyDE's: changing it (or the secret key) only makes every cached answer a miss.
"""
HYDE_CACHE_PURPOSE: Final[bytes] = b"exactdocs hyde cache v1"
"""HKDF context (``purpose``) of the key of the HMAC that hashes the queries in HyDE's cache.

Its own context: the hashes cannot be checked against a list of likely queries without the
instance's secret key. Changing it (or the secret key) only makes every cached answer a miss.
"""
_OWNER_ONLY: Final[int] = 0o600
"""File mode of the secret key file: readable by its owner only."""

# ---------------------------------------------------------------- move_to_postgres (#698)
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

# ---------------------------------------------------------------- settings
LOCAL_HOSTS: Final[tuple[str, ...]] = ("localhost", "127.0.0.1", "::1")
"""Hosts every instance accepts; anything else must be listed in EXACTDOCS_ALLOWED_HOSTS."""
SIGN_IN_PRESETS: Final[Mapping[str, Mapping[str, object]]] = MappingProxyType(
    {
        "discord": MappingProxyType(
            {
                "display_name": "Discord",
                "issuer": "https://discord.com",
                "authorization_url": "https://discord.com/oauth2/authorize",
                "token_url": "https://discord.com/api/oauth2/token",
                "userinfo_url": "https://discord.com/api/users/@me",
                "subject_claim": "id",
                "username_claim": "username",
                "scopes": ("identify", "email"),
            }
        ),
        "google": MappingProxyType(
            {
                "display_name": "Google",
                "issuer": "https://accounts.google.com",
                "scopes": ("openid", "email", "profile"),
            }
        ),
        "microsoft": MappingProxyType({"display_name": "Microsoft"}),
    }
)
"""What the provider presets (``kind = "discord"``, ``"google"``, ``"microsoft"``) set: an
operator gives only the client ID and secret (and Microsoft's ``tenant``). Discord is OAuth2
(its user ID is the subject); Google and Microsoft are OpenID Connect."""
PRESET_FIXED_FIELDS: Final[frozenset[str]] = frozenset(
    {"issuer", "authorization_url", "token_url", "userinfo_url", "base_url", "api_url"}
)
"""Fields a preset sets itself: a provider of a preset kind that sets one is refused."""
MICROSOFT_LOGIN: Final[str] = "https://login.microsoftonline.com"
"""Microsoft Entra ID's sign-in host: tenants' issuers are ``<this>/<tenant ID>/v2.0``."""
MICROSOFT_MULTI_TENANTS: Final[frozenset[str]] = frozenset({"common", "organizations"})
"""Microsoft tenants that stand for many directories: tokens come from each person's own one,
whose ID (``tid``) is in the issuer."""
MICROSOFT_CONSUMERS: Final[str] = "consumers"
"""Microsoft's tenant of personal accounts (Outlook.com, Xbox)."""
MICROSOFT_CONSUMERS_TENANT_ID: Final[str] = "9188040d-6c67-4c5b-b112-36a304b66dad"
"""The directory ID of Microsoft's personal accounts: the ``consumers`` issuer names it."""
GOOGLE_AUTHORIZATION_PARAMS: Final[Mapping[str, str]] = MappingProxyType({"access_type": "offline"})
"""Google sends a refresh token only when asked this way (OIDC's ``offline_access`` scope is
refused there), and only at the person's first consent."""

# ---------------------------------------------------------------- indexes.backends (#352)
DATABASE_BACKEND: Final[str] = "database"
"""``EXACTDOCS_SEARCH_BACKEND`` / ``EXACTDOCS_VECTOR_BACKEND`` for ExactDocs' own database (the
default): SQLite FTS5 and sqlite-vec, or PostgreSQL full-text search, pg_search and pgvector."""
INDEX_BACKENDS: Final[Mapping[str, IndexBackendKind]] = MappingProxyType(
    {
        "memory": IndexBackendKind(
            name="memory",
            module="exactdocs.retrieval.adapters.driven.memory_index",
            search="search_backend",
            vectors="vector_backend",
            production=False,
        ),
        "azure_search": IndexBackendKind(
            name="azure_search",
            module="exactdocs.retrieval.adapters.driven.azure_search_index",
            search="search_backend",
            vectors="vector_backend",
            extra="azure-search",
            # `azure` is a namespace shared with the `ai` extra's azure-identity (sync): only
            # this module imports the search SDK.
            packages=("azure.search",),
            outbound=True,
        ),
        "chroma": IndexBackendKind(
            name="chroma",
            module="exactdocs.retrieval.adapters.driven.chroma_index",
            search=None,
            vectors="vector_backend",
            extra="chroma",
            packages=("chromadb",),
            outbound=True,
        ),
        "duckdb": IndexBackendKind(
            name="duckdb",
            module="exactdocs.retrieval.adapters.driven.duckdb_index",
            search="search_backend",
            vectors="vector_backend",
            extra="duckdb",
            packages=("duckdb", "duckdb_extension_fts"),
        ),
        "elasticsearch": IndexBackendKind(
            name="elasticsearch",
            module="exactdocs.retrieval.adapters.driven.elasticsearch_index",
            search="search_backend",
            vectors="vector_backend",
            extra="elasticsearch",
            packages=("elasticsearch", "elastic_transport"),
            outbound=True,
        ),
        "lancedb": IndexBackendKind(
            name="lancedb",
            module="exactdocs.retrieval.adapters.driven.lancedb_index",
            search="search_backend",
            vectors="vector_backend",
            extra="lancedb",
            packages=("lancedb", "pyarrow"),
        ),
        "libsql": IndexBackendKind(
            name="libsql",
            module="exactdocs.retrieval.adapters.driven.libsql_index",
            search="search_backend",
            vectors="vector_backend",
            extra="libsql",
            packages=("libsql",),
            outbound=True,
        ),
        "milvus": IndexBackendKind(
            name="milvus",
            module="exactdocs.retrieval.adapters.driven.milvus_index",
            search=None,
            vectors="vector_backend",
            extra="milvus",
            packages=("pymilvus", "milvus_lite"),
            outbound=True,
        ),
        "mongodb": IndexBackendKind(
            name="mongodb",
            module="exactdocs.retrieval.adapters.driven.mongodb_index",
            search="search_backend",
            vectors="vector_backend",
            extra="mongodb",
            packages=("pymongo", "bson", "gridfs"),
            outbound=True,
        ),
        "opensearch": IndexBackendKind(
            name="opensearch",
            module="exactdocs.retrieval.adapters.driven.opensearch_index",
            search="search_backend",
            vectors="vector_backend",
            extra="opensearch",
            packages=("opensearchpy",),
            outbound=True,
        ),
        "pinecone": IndexBackendKind(
            name="pinecone",
            module="exactdocs.retrieval.adapters.driven.pinecone_index",
            search=None,
            vectors="vector_backend",
            extra="pinecone",
            packages=("pinecone",),
            outbound=True,
        ),
        "qdrant": IndexBackendKind(
            name="qdrant",
            module="exactdocs.retrieval.adapters.driven.qdrant_index",
            search=None,
            vectors="vector_backend",
            extra="qdrant",
            packages=("qdrant_client",),
            outbound=True,
        ),
        "redis": IndexBackendKind(
            name="redis",
            module="exactdocs.retrieval.adapters.driven.redis_index",
            search="search_backend",
            vectors="vector_backend",
            extra="redis",
            packages=("redis",),
            outbound=True,
        ),
        "weaviate": IndexBackendKind(
            name="weaviate",
            module="exactdocs.retrieval.adapters.driven.weaviate_index",
            search="search_backend",
            vectors="vector_backend",
            extra="weaviate",
            packages=("weaviate",),
            outbound=True,
        ),
    }
)
"""The external index backends, by name. Adding one is one adapter module in
``retrieval/adapters/driven``, its optional extra in ``pyproject.toml``, one entry here, and its
case in the shared contract suites (``tests/fixtures/index_backends.py``)."""
INDEX_BACKEND_SECRET_SUFFIXES: Final[tuple[str, ...]] = (
    "api_key",
    "apikey",
    "key",
    "password",
    "secret",
    "token",
    "credentials",
)
"""``[index_backends.<name>]`` options the TOML file may not hold: secrets come from the
environment (``EXACTDOCS_INDEX_BACKENDS__<NAME>__<OPTION>``) or an option ending in ``_file``."""
INDEX_DRIFT_CHECK_SECONDS: Final[float] = 300.0
"""How often a server compares its external indexes with the database (first at start);
``/healthz`` reports what the last check found."""
INDEX_DRIFT_LOGGED: Final[int] = 10
"""Drifted versions a check names in the log; the rest are counted."""

# ---------------------------------------------------------------- exit codes of the CLI
EXIT_FAILED: Final[int] = 1
"""The command failed (the server answered with an error, or a job failed)."""
EXIT_USAGE: Final[int] = 2
"""The command line or a value in it is invalid."""
EXIT_NOT_FOUND: Final[int] = 3
"""The library, version or job does not exist."""
EXIT_CONFLICT: Final[int] = 4
"""The request conflicts with the server's state (e.g. an import is already running)."""
EXIT_AUTH: Final[int] = 5
"""The server refused the credentials, or none are configured."""
EXIT_IMPORT: Final[int] = 6
"""The import the command waited for did not complete."""

# ---------------------------------------------------------------- bridges
STATUSES: Final[dict[ManifestState, ManifestStatus]] = {
    ManifestState.PENDING: ManifestStatus.PENDING,
    ManifestState.ACTIVE: ManifestStatus.ACTIVE,
    ManifestState.SUPERSEDED: ManifestStatus.SUPERSEDED,
}
"""Retrieval's status of each catalog manifest state.

Explicit, so a state the catalog adds later cannot crash retrieval: it maps to ``OTHER`` (kept).
"""

# ---------------------------------------------------------------- rest
ERROR_DESCRIPTIONS: Final[dict[int, str]] = {
    400: "The request cannot be processed (error code in `error`).",
    401: "The caller is not signed in, or the credentials are wrong (`unauthenticated`).",
    403: (
        "Refused: the instance has no admin account yet (`setup_required`), or the caller "
        "may not do this (`forbidden`)."
    ),
    404: "The thing does not exist or is not visible to the caller.",
    409: "The request conflicts with the current state.",
    422: "A field is invalid (`fields` names them) or a business rule is violated.",
}
"""The error answers every ``/api/v1`` operation documents, by status."""
DOCSTRING_SECTIONS: Final[frozenset[str]] = frozenset(
    {"Args:", "Arguments:", "Returns:", "Return:", "Yields:", "Raises:"}
)
"""Google docstring sections that end an operation's OpenAPI description."""

# ---------------------------------------------------------------- telemetry, otlp
SERVICE_NAME: Final[str] = "exactdocs"
"""``service.name`` of the exported telemetry, unless ``OTEL_SERVICE_NAME`` names another."""
CERTIFICATE_VARIABLE: Final[str] = "OTEL_EXPORTER_OTLP_CERTIFICATE"
"""The standard variable naming the CA file of the collector's TLS; when set, it wins over the
outbound CA bundle (#538)."""
OTLP_ENDPOINT_VARIABLE: Final[str] = "OTEL_EXPORTER_OTLP_ENDPOINT"
"""The collector for every signal; ``OTEL_EXPORTER_OTLP_<SIGNAL>_ENDPOINT`` names one per signal.
With neither set, that signal is not exported (there is no default collector).
"""
EXPORTER_VARIABLE: Final[str] = "OTEL_{}_EXPORTER"
"""``OTEL_TRACES_EXPORTER`` / ``OTEL_METRICS_EXPORTER``: ``none`` turns that signal off."""
QUERY_TEXT_PARAMETERS: Final[frozenset[str]] = frozenset({"q", "query", "libraryName", "url"})
"""URL query parameters whose value is search input (or a repository URL that may carry a token):
redacted from request spans unless the operator opted in to query text.
"""
PROMPT_SPAN_ATTRIBUTES: Final[frozenset[str]] = frozenset(
    {
        "gen_ai.input.messages",
        "gen_ai.output.messages",
        "gen_ai.system_instructions",
        "gen_ai.tool.call.arguments",
        "gen_ai.tool.call.result",
        # pydantic-ai's older attribute names (instrumentation version 2) and its agent run's
        # message history and output: the same text under other keys.
        "tool_arguments",
        "tool_response",
        "pydantic_ai.all_messages",
        "final_result",
    }
)
"""What a model was sent and answered, and what an agent's tools were called with and returned
(pydantic-ai's instrumentation): always left out, even with the query text opted in.
``include_content=False`` is the first guard, this the second (docs/decisions/ai-retrieval/cost.md,
*Telemetry*)."""
GEN_AI_PREFIX: Final[str] = "gen_ai."
"""OpenTelemetry's generative AI attributes: any ``gen_ai.<...>.messages`` one is a prompt too."""
MESSAGES_SUFFIX: Final[str] = ".messages"
"""The end of a ``gen_ai`` attribute that holds messages (``gen_ai.input.messages``)."""
SCRUBBED_SPAN_ATTRIBUTES: Final[frozenset[str]] = frozenset(
    {"enduser.id", "enduser.scope", *PROMPT_SPAN_ATTRIBUTES}
)
"""Who called (FastMCP puts the token's client ID and scopes on every MCP span), left out unless
the operator opted in, like the query text they would tie to a person; and the prompts, always.
"""
SCRUBBED_EXCEPTION_ATTRIBUTES: Final[frozenset[str]] = frozenset(
    {"exception.message", "exception.stacktrace"}
)
"""Left out of exception events unless the operator opted in: they can quote the input."""
REDACTED: Final[str] = "REDACTED"
"""What a redacted URL query value is replaced with."""
URL_QUERY_ATTRIBUTE: Final[str] = "url.query"
"""The request span attribute with the URL's query string (OpenTelemetry semantic conventions)."""
SDK_MODULE: Final[str] = "exactdocs.bootstrap.telemetry.otel"
"""The module that sets up the OpenTelemetry SDK, loaded only when telemetry or metrics are on."""
JOB_TRACER_NAME: Final[str] = "exactdocs.ingestion"
"""OpenTelemetry instrumentation scope of the job spans and metrics."""
METRICS_PATH: Final[str] = "/metrics"
"""Where Prometheus scrapes the metrics, with ``EXACTDOCS_METRICS`` on (404 otherwise)."""
UNTRACED_PATHS: Final[frozenset[str]] = PROBE_PATHS | {METRICS_PATH}
"""Requests that get no span and count in no request metric: the probes and the scrapes, which
poll on a timer and would drown what users do.
"""
JOB_DURATION_METRIC: Final[str] = "exactdocs.job.duration"
"""Histogram of how long each job ran, by kind (``import``, ``refresh``: a branch sync...)."""
JOB_KIND_ATTRIBUTE: Final[str] = "exactdocs.job.kind"
"""The attribute naming a job's kind on its span and its metric."""
ERROR_TYPE_ATTRIBUTE: Final[str] = "error.type"
"""The metric attribute naming the exception class of a failed job (semantic conventions)."""
JOB_DURATION_BUCKETS: Final[tuple[float, ...]] = (
    0.1, 0.5, 1, 2.5, 5, 10, 30, 60, 120, 300, 600, 1800, 3600,
)  # fmt: skip
"""Bucket bounds of the job duration histogram, in seconds: from a no-op sync to a large import."""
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


# ---------------------------------------------------------------- settings / ai.models (#241)
SETTINGS_FILE_VARIABLE: Final[str] = "EXACTDOCS_CONFIG_FILE"
"""Names the server's optional TOML configuration file; the environment wins over it. The CLI
client's credentials file is another one (``CONFIG_FILE_VARIABLE``).
"""
SECRETS_REFUSED_IN_FILE: Final[frozenset[str]] = frozenset(
    {"secret_key", "secret_key_previous", "metrics_token"}
)
"""Top-level settings the configuration file may not hold: secrets come from the environment."""
NAMED_MODEL_KINDS: Final[frozenset[str]] = frozenset(
    {"anthropic", "google", "google-vertex", "openai", "system-one"}
)
"""Provider kinds whose API serves the models pydantic-ai's profiles name (#421): a model they
do not know to think takes no thinking level. Behind every other kind (an OpenAI-compatible
endpoint) a model pydantic-ai does not know gets ``reasoning_effort`` all the same. The System
One API's decision models take none either."""
DEFAULT_BASE_URLS: Final[dict[str, str]] = {
    "openai": "https://api.openai.com/v1",
    "openrouter": "https://openrouter.ai/api/v1",
    "anthropic": "https://api.anthropic.com",
    "google": "https://generativelanguage.googleapis.com/",
    "deepseek": "https://api.deepseek.com",
    "together": "https://api.together.xyz/v1",
    "fireworks": "https://api.fireworks.ai/inference/v1",
    "cerebras": "https://api.cerebras.ai/v1",
    "github": "https://models.github.ai/inference",  # pydantic-ai's provider is deprecated
    "vercel": "https://ai-gateway.vercel.sh/v1",
    "moonshotai": "https://api.moonshot.ai/v1",
    "heroku": "https://us.inference.heroku.com/v1",
    "nebius": "https://api.studio.nebius.com/v1",
    "ovhcloud": "https://oai.endpoints.kepler.ai.cloud.ovh.net/v1",
    "sambanova": "https://api.sambanova.ai/v1",
    "alibaba": "https://dashscope-intl.aliyuncs.com/compatible-mode/v1",
}
"""The endpoint of each hosted kind, passed explicitly (pydantic-ai's own defaults, 2.73.0) so no
SDK ever falls back to a ``*_BASE_URL`` environment variable.
"""
AZURE_OPENAI_HOST: Final[re.Pattern[str]] = re.compile(r"[a-z0-9-]+\.openai\.azure\.com")
"""An Azure OpenAI endpoint derived from ``resource``."""
FOUNDRY_HOST: Final[re.Pattern[str]] = re.compile(r"[a-z0-9-]+\.services\.ai\.azure\.com")
"""An Azure AI Foundry endpoint derived from ``resource``."""
BEDROCK_HOST: Final[re.Pattern[str]] = re.compile(r"bedrock-runtime\.[a-z0-9-]+\.amazonaws\.com")
"""An Amazon Bedrock runtime endpoint derived from ``location`` (the AWS region)."""
VERTEX_HOST: Final[re.Pattern[str]] = re.compile(
    r"(aiplatform|[a-z0-9-]+-aiplatform|aiplatform\.(us|eu)\.rep)\.googleapis\.com"
)
"""A Vertex AI endpoint: global, regional (``<location>-aiplatform``) or multi-region."""
RERANK_DIALECTS: Final[dict[str, str]] = {
    "openai-compatible": "cohere",
    "vllm": "cohere",
    "litellm": "cohere",
    "tei": "tei",
}
"""The rerank dialect (``RerankDialect``) of each provider kind that has a rerank API: the
Cohere-compatible ``/rerank`` (Cohere, Jina, Voyage and Azure AI Foundry through
``openai-compatible``), or TEI's."""
AI_SDK_MODULE: Final[str] = "exactdocs.bootstrap.ai.models_sdk"
"""The module that imports pydantic-ai and the provider SDKs: loaded only once a role is used."""
NO_KEY: Final[str] = "unused"
"""The key sent by a profile without one, instead of letting an SDK read ``*_API_KEY``."""
AZURE_SCOPE: Final[str] = "https://cognitiveservices.azure.com/.default"
"""The Entra ID scope of Azure OpenAI and Azure AI Foundry tokens."""
GOOGLE_SCOPE: Final[str] = "https://www.googleapis.com/auth/cloud-platform"
"""The scope of Google service-account and ADC credentials (Vertex AI)."""
AMBIENT_HEADERS: Final[frozenset[str]] = frozenset({"openai-organization", "openai-project"})
"""Headers the OpenAI SDK fills from ``OPENAI_ORG_ID`` / ``OPENAI_PROJECT_ID``: dropped from every
call unless the profile's own headers set them.
"""
SDK_HEADER_VARIABLES: Final[tuple[str, ...]] = ("OPENAI_CUSTOM_HEADERS", "ANTHROPIC_CUSTOM_HEADERS")
"""Variables the OpenAI and Anthropic SDKs merge into every request after the key: removed from
the process before any SDK client is built.
"""
CHECK_PROMPT: Final[str] = "Reply with the single word OK."
"""What ``exactdocs ai check`` asks a chat model."""
CHECK_MAX_TOKENS: Final[int] = 16
"""Output cap of a chat model check."""
CHECK_TEXT: Final[str] = "ExactDocs connectivity check"
"""What a check embeds, reranks against itself, and has a decision model judge."""
CHECK_QUESTION: Final[str] = "Is this text a connectivity check?"
"""The one yes/no question ``exactdocs ai check`` asks a decision model in the ``judge`` role."""
WINDOW_RESET_GRACE_SECONDS: Final[float] = 5.0
"""Embedding is queued again this long after each UTC midnight, once the spend windows reset."""

REQUEUE_JITTER_SECONDS: Final[float] = 300.0
"""At most this many seconds more, at random, before the midnight re-queue: processes and
instances sharing a provider do not all wake together."""
USAGE_FLUSH_SECONDS: Final[float] = 10.0
"""How often a serving process writes the usage counts it added up in memory (#510), so a
request never waits for the database; a stop writes what is left. On PostgreSQL another
process's counts reach the reports within this time."""
USAGE_STOP_SECONDS: Final[float] = 3.0
"""How long a stopping process waits for its last write of the usage counts; then it logs what
it lost and stops."""
UPKEEP_STOP_SECONDS: Final[float] = 5.0
"""How long a stopping server waits for its cancelled nightly upkeep (embedding queueing and
cache pruning) to end; then it logs a warning and cancels it again (#308). Well under the 10 s
``docker stop`` grace, so the job worker's stop and the engine's dispose still fit after it."""
UPKEEP_RECANCEL_SECONDS: Final[float] = 1.0
"""How long a stopping server waits for its upkeep after cancelling it a second time; then it
stops without it (#308)."""
REQUEUE_LOCK_KEY: Final[str] = "exactdocs:embedding:requeue"
"""The PostgreSQL advisory lock whose holder runs the midnight re-queue of embedding."""
REQUEUE_TRY_LOCK: Final[str] = "SELECT pg_try_advisory_lock(hashtextextended(:key, 0))"
"""Takes the re-queue's session lock if no other process holds it, without waiting."""
REQUEUE_UNLOCK: Final[str] = "SELECT pg_advisory_unlock(hashtextextended(:key, 0))"
"""Releases one hold of the re-queue's session lock."""

# ---------------------------------------------------------------- local models (#245)
LOCAL_SDK_MODULE: Final[str] = "exactdocs.bootstrap.ai.local_sdk"
"""The module that imports fastembed (the ``[local]`` extra): loaded only once a local model is
used."""
HUB_CLIENT_MODULE: Final[str] = "exactdocs.bootstrap.ai.hub"
"""The Hugging Face Hub's client behind the outbound settings (#538), imported by ``models pull``
only: it imports ``httpx`` and the Hub, which come with the ``[local]`` extra."""
ENTRA_URL: Final[str] = "https://login.microsoftonline.com"
"""Entra ID's sign-in endpoint: the instance's proxy for it is what the Entra ID credentials of
an AI profile get with ``ai.use_instance_proxy`` (#538)."""
HUB_TIMEOUT_SECONDS: Final[float] = 60.0
"""The Hub client's timeout where a call of the Hub sets none (a read of a large file)."""
PROXY_FAILURE_MARKERS: Final[tuple[str, ...]] = ("the proxy ", "through the proxy ")
"""How the messages of ``exactdocs_kernel.proxy_failure`` read: an error saying either is the one
that names the proxy and the host."""
LOCAL_EXTRA: Final[str] = (
    "install exactdocs[local] (uvx --from 'exactdocs[local]' exactdocs, or the -local image)"
)
"""What a ``local`` profile needs when fastembed or ONNX Runtime is not installed."""
LOCAL_MODULES: Final[tuple[str, ...]] = ("fastembed", "onnxruntime")
"""The modules a ``local`` profile's models import."""
DEFAULT_LOCAL_EMBEDDING: Final[str] = "BAAI/bge-small-en-v1.5"
"""The default local embedding model (384 dimensions, 67 MB quantized ONNX)."""
DEFAULT_LOCAL_RERANKER: Final[str] = "Xenova/ms-marco-MiniLM-L-6-v2"
"""The default local cross-encoder (91 MB)."""
MODELS_SUBDIR: Final[str] = "models"
"""Where models live in the data directory unless ``EXACTDOCS_MODELS_DIR`` says otherwise."""
MCP_OAUTH_SUBDIR: Final[str] = "mcp-oauth"
"""Under the data directory: the MCP OAuth proxy's encrypted registrations and tokens."""
MODEL_MARKER: Final[str] = "exactdocs-model.json"
"""Written last by ``exactdocs models pull`` in a model's folder: the model is complete."""
MODEL_NAME: Final[re.Pattern[str]] = re.compile(
    r"[A-Za-z0-9][A-Za-z0-9._-]{0,95}(/[A-Za-z0-9][A-Za-z0-9._-]{0,95})?"
)
"""A model name as fastembed lists it (``<org>/<name>``): also its folder in the models
directory, so no ``..``, no absolute path."""
LOCAL_DOCUMENT_WORKERS: Final[int] = 1
"""Embedding batches (the background jobs) that run at once: one, on a pool of its own."""
LOCAL_QUERY_WORKERS: Final[int] = 2
"""Query embeddings and reranks that run at once, on a pool of their own: a search never waits
behind an embedding job's batches."""
LOCAL_MEMORY_ARENA: Final[bool] = False
"""ONNX Runtime's CPU memory arena: off, so memory a batch used is given back. Embedding the
fixture library (bge-small, 2 threads, batches of 16) ended at 493 MB with it off, 510 MB on,
at the same speed (#278)."""
PINNED_MODEL_REVISIONS: Final[dict[str, str]] = {
    "BAAI/bge-small-en-v1.5": "aa8f8b060edb00e03bfdd08813a2949946c8ba55",
    "Xenova/ms-marco-MiniLM-L-6-v2": "a09144355adeed5f58c8ed011d209bf8ee5a1fec",
    "Alibaba-NLP/gte-reranker-modernbert-base": "f7481e6055501a30fb19d090657df9ec1f79ab2c",
    "Alibaba-NLP/gte-reranker-modernbert-base-int8": "f7481e6055501a30fb19d090657df9ec1f79ab2c",
}
"""The Hub commit each default or recommended model is pulled at (Qdrant/bge-small-en-v1.5-onnx-Q
of 2026-09-24, Xenova/ms-marco-MiniLM-L-6-v2 of 2025-06-30, gte-reranker-modernbert-base of
2025-07-04): a pull is reproducible, and a model pulled at another commit is refused until it is
pulled again. Other models are pulled at the commit ``main`` points to then, which the marker
records."""
MODERNBERT_RERANKER: Final[str] = "Alibaba-NLP/gte-reranker-modernbert-base"
"""The recommended local cross-encoder (#744): 150M parameters, Apache-2.0, 8,192-token window.
On the golden set's held-out part it lifts BM25's recall@1 from 69.9% to 83.5% (#735)."""
MODERNBERT_RERANKER_INT8: Final[str] = f"{MODERNBERT_RERANKER}-int8"
"""The same model quantized to 8 bits (its repository's ``onnx/model_int8.onnx``)."""
CUSTOM_CROSS_ENCODERS: Final[dict[str, tuple[str, str, float]]] = {
    MODERNBERT_RERANKER: (MODERNBERT_RERANKER, "onnx/model.onnx", 0.6),
    MODERNBERT_RERANKER_INT8: (MODERNBERT_RERANKER, "onnx/model_int8.onnx", 0.15),
}
"""Cross-encoders fastembed does not list, registered with it when it is imported: model ->
(Hub repository, ONNX file in it, size in GB). The model's own repository ships the ONNX export."""
CROSS_ENCODER_MAX_TOKENS: Final[dict[str, int]] = {
    MODERNBERT_RERANKER: 1024,
    MODERNBERT_RERANKER_INT8: 1024,
}
"""Token window a cross-encoder reads per query and candidate, where it is shorter than the
model's own: ModernBERT's 8,192 tokens cost time and were not what was measured (1,024, #735)."""
LOCAL_PROFILE: Final[str] = "local"
"""The profile name the docs' ``local:<model>`` roles use."""
LOCAL_PROFILE_HINT: Final[str] = "EXACTDOCS_AI__PROVIDERS__LOCAL__KIND=local"
"""How an operator declares the ``local`` profile a ``local:<model>`` role names."""
HUB_FILES: Final[tuple[str, ...]] = (
    "config.json",
    "tokenizer.json",
    "tokenizer_config.json",
    "special_tokens_map.json",
)
"""The tokenizer and configuration files fetched with a model's ONNX file."""
TOKENIZER_FILES: Final[tuple[str, ...]] = ("tokenizer.json", "tokenizer_config.json")
"""Files a pulled model must have besides its ONNX file (the others are optional)."""

# ---------------------------------------------------------------- release_check (#736)
RELEASE_SOURCE: Final[str] = "https://pypi.org/pypi/exactdocs/json"
"""Where the release check asks for the latest stable release: PyPI's JSON API for the package
(``info.version``), the index ``uvx exactdocs`` installs from."""
RELEASE_NOTES: Final[str] = "https://github.com/SirCypkowskyy/ExactDocs/releases/tag/v{version}"
"""The release notes of a release, by its version."""
RELEASE_CHECK_EVERY: Final[float] = 86_400.0
"""Seconds between two requests for the latest release: at most one a day, across restarts and
processes (the time of the last one is kept in the database)."""
RELEASE_CHECK_POLL_SECONDS: Final[float] = 3_600.0
"""How often a server looks whether a request for the latest release is due (no request unless
the check is on and the last one is a day old)."""
RELEASE_CHECK_TIMEOUT: Final[float] = 5.0
"""Seconds the request for the latest release may take, connecting included."""
RELEASE_CHECK_STOP_SECONDS: Final[float] = 5.0
"""How long a stopping server waits for a release check in flight before it stops without it."""
