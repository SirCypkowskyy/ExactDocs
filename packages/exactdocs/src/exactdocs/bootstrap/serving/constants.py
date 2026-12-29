"""What the HTTP app serves around the domains.

Paths, probes, the REST envelope, MCP tool arguments, the usage meter and the release check
(#736).
"""

import re
import sqlite3
from collections.abc import Mapping
from pathlib import Path
from types import MappingProxyType
from typing import Final, Literal

from exactdocs.retrieval.errors import IndexBackendUnavailableError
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

WEB_DIST: Final[Path] = Path(__file__).parent.parent.parent / "_web"
"""Built web UI, copied into the package by CI / the Docker build (see web/README.md)."""
MCP_PATH: Final[str] = "/mcp"
"""Where the HTTP app serves MCP."""
_UNSAFE_METHODS: Final[frozenset[str]] = frozenset({"POST", "PUT", "PATCH", "DELETE"})
"""Methods that change state, so a browser request with them must come from a trusted origin."""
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
type LibraryArgument = Literal["library", "libraryId"]
"""A tool argument that names a library: the values of ``LIBRARY_ARGUMENTS``."""
LIBRARY_ARGUMENTS: Final[frozenset[LibraryArgument]] = frozenset({"library", "libraryId"})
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
REQUEST_ID_HEADER: Final[str] = "X-Request-Id"
"""Header of every HTTP answer with the ID the server gave the request."""
REQUEST_ID_BYTES: Final[int] = 8
"""Random bytes in a request ID: 16 hex digits, short enough to read out."""
UNAVAILABLE_TOOL_ERROR: Final[str] = (
    "temporarily_unavailable: the server could not answer in time. Try the same call again once, "
    "in about 10 s; if it fails again, tell the user (reference {reference})"
)
"""What an agent reads when a tool failed on a timeout or a busy or lost database (#1200)."""
INTERNAL_TOOL_ERROR: Final[str] = (
    "internal_error: the server failed on this call. The same call will most likely fail again: "
    "do not repeat it, tell the user (reference {reference})"
)
"""What an agent reads when a tool failed in a way the server did not expect (#1200)."""
PASSING_SQLITE_CODES: Final[frozenset[int]] = frozenset(
    {sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED}
)
"""SQLite's primary result codes of a failure that passes: another connection holds the lock."""
PASSING_SQLSTATES: Final[frozenset[str]] = frozenset(
    {
        "08000",  # connection exception
        "08001",  # the client could not connect
        "08003",  # the connection does not exist
        "08004",  # the server refused the connection
        "08006",  # connection failure
        "40001",  # serialization failure
        "40P01",  # deadlock
        "53200",  # out of memory
        "53300",  # too many connections
        "55P03",  # lock not available
        "57014",  # query canceled, by the statement timeout
        "57P01",  # admin shutdown
        "57P02",  # crash shutdown
        "57P03",  # cannot connect now: starting up or shutting down
        "57P05",  # idle session timeout
    }
)
"""PostgreSQL's codes of a failure that passes. The driver has the same exception class for a full
disk or a statement over a limit, which fail again."""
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
USAGE_STOP_SECONDS: Final[float] = 3.0
"""How long a stopping process waits for its last write of the usage counts; then it logs what
it lost and stops."""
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
