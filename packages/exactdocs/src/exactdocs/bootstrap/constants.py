"""Constants of ``exactdocs.bootstrap`` that its root modules read.

Each is ``Final`` and documented (docs/architecture/conventions.md). A subpackage keeps the
constants only it reads in its own ``constants.py``, and one that two subpackages share lives
with the subpackage that defines it. What is left here: the container's files in the data
directory, its executor slots and how long it waits for its loops when it stops; the MCP error
code, app renderer and skill that ``mcp.py`` serves; and the hosts, sign-in presets and settings
file that ``settings.py`` reads. ``http.py`` takes its paths from ``serving/constants.py``, which
must hold ``OPENAPI_PATH``, so that ``create_app`` names one constants module. A private constant
is imported from its module by its one user.
"""

from collections.abc import Mapping
from pathlib import Path
from types import MappingProxyType
from typing import Final

from exactdocs.bootstrap.storage.constants import POSTGRES_DRIVER

WORK_DIR: Final[str] = "work"
"""Under the data dir: one folder per running git fetch."""
KNOWN_HOSTS_FILE: Final[str] = "known_hosts"
"""Under the data dir: SSH host keys, the big three pre-seeded."""
JOBS_FILE: Final[str] = (
    "jobs.sqlite"  # under the data dir: DBOS's workflows, the durable steps of jobs
)
"""Under the data dir: DBOS's workflows, the durable steps of jobs."""
USAGE_FLUSH_SECONDS: Final[float] = 10.0
"""How often a serving process writes the usage counts it added up in memory (#510), so a
request never waits for the database; a stop writes what is left. On PostgreSQL another
process's counts reach the reports within this time."""
UPKEEP_STOP_SECONDS: Final[float] = 5.0
"""How long a stopping server waits for its cancelled nightly upkeep (embedding queueing and
cache pruning) to end; then it logs a warning and cancels it again (#308). Well under the 10 s
``docker stop`` grace, so the job worker's stop and the engine's dispose still fit after it."""
UPKEEP_RECANCEL_SECONDS: Final[float] = 1.0
"""How long a stopping server waits for its upkeep after cancelling it a second time; then it
stops without it (#308)."""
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
POSTGRES_DRIVERS: Final[frozenset[str]] = frozenset({"postgresql", POSTGRES_DRIVER})
"""How `EXACTDOCS_DATABASE_URL` may name PostgreSQL; both mean psycopg 3."""
LIBSQL_SCHEME: Final[str] = "libsql"
"""How `EXACTDOCS_DATABASE_URL` names a libSQL server (#474): ``libsql://host[:port]``."""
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
SETTINGS_FILE_VARIABLE: Final[str] = "EXACTDOCS_CONFIG_FILE"
"""Names the server's optional TOML configuration file; the environment wins over it. The CLI
client's credentials file is another one (``CONFIG_FILE_VARIABLE``).
"""
SECRETS_REFUSED_IN_FILE: Final[frozenset[str]] = frozenset(
    {"secret_key", "secret_key_previous", "metrics_token"}
)
"""Top-level settings the configuration file may not hold: secrets come from the environment."""
RESOURCE_NOT_FOUND: Final[int] = -32002
"""JSON-RPC error code MCP uses for a resource that does not exist."""
SKILL_PATH: Final[Path] = Path(__file__).parent / "skill" / "SKILL.md"
"""The agent skill the server ships and serves as an MCP resource."""
APP_RENDERER_URI: Final[str] = "ui://exactdocs/renderer.html"
"""The MCP Apps UI resource of ``view_article`` and ``view_search``: Prefab's renderer, bundled
into one page, so a host loads nothing from a third party (FastMCP's own ``app=True`` renderer
loads Prefab from a CDN)."""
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
MODELS_SUBDIR: Final[str] = "models"
"""Where models live in the data directory unless ``EXACTDOCS_MODELS_DIR`` says otherwise."""
