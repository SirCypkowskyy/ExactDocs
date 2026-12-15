"""The ``exactdocs`` command line.

Its commands and exit codes, its HTTP client and the outbound variables it shares with the
server, backups and ``mcp-config``.
"""

import re
from collections.abc import Mapping
from types import MappingProxyType
from typing import Final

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
SHUTDOWN_GRACE_SECONDS: Final[int] = 30
"""On PostgreSQL, how long `serve` lets open connections finish when it stops (uvicorn's
`timeout_graceful_shutdown`), so a process that lost its executor slot is gone soon."""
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
CLIENTS: Final[tuple[str, ...]] = ("claude", "claude-desktop", "cursor", "vscode", "codex")
"""MCP clients ``exactdocs mcp-config`` writes a configuration for."""
NAME: Final[str] = "exactdocs"
"""Name of the server in MCP client configurations."""
STDIO: Final[dict[str, str | list[str]]] = {
    "command": "uvx",
    "args": ["exactdocs", "serve", "--stdio"],
}
"""How an MCP client starts the server over stdio."""
PLACEHOLDER: Final[str] = "<your-exactdocs-token>"
"""For clients that cannot expand environment variables."""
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
PROXY_FAILURE_MARKERS: Final[tuple[str, ...]] = ("the proxy ", "through the proxy ")
"""How the messages of ``exactdocs_kernel.proxy_failure`` read: an error saying either is the one
that names the proxy and the host."""
