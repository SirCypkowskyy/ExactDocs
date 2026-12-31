"""The services the server uses, the second part of Settings."""

from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import Field, SecretStr
from pydantic_settings import NoDecode

from exactdocs.bootstrap.indexes.constants import DATABASE_BACKEND
from exactdocs.bootstrap.settings._ai._section import AiSettings
from exactdocs.bootstrap.settings._auth._section import AuthSettings
from exactdocs.bootstrap.settings._github_app import GitHubAppSettings
from exactdocs.bootstrap.settings._instance import InstanceSettings
from exactdocs.bootstrap.settings._usage import UsageSettings
from exactdocs.ingestion.constants import DEFAULT_MCP_IMPORT_HOSTS


class ServiceSettings(InstanceSettings):
    """The services the server uses: AI, backends, telemetry, network, sign-in, usage."""

    ai: AiSettings = Field(default_factory=AiSettings)
    """AI retrieval (`EXACTDOCS_AI__...`, or `[ai]` in the `EXACTDOCS_CONFIG_FILE` TOML file;
    docs/decisions/ai-retrieval/configuration.md): the instance mode, provider profiles and model
    roles.
    """
    search_backend: str = DATABASE_BACKEND
    """Where full-text search runs: `database` (the default: SQLite FTS5, or PostgreSQL's
    full-text search or pg_search) or a registered external backend (`memory` is for tests).
    The database keeps every chunk; the backend holds a copy that `exactdocs index rebuild`
    writes again. A configured backend that cannot be reached stops the start, naming it.
    """
    vector_backend: str = DATABASE_BACKEND
    """Where vector searches run: `database` (the default: sqlite-vec, or pgvector) or a
    registered external backend. The database's store still keeps every vector (an embedding is
    paid once); the backend holds a copy per version.
    """
    index_backends: dict[str, dict[str, Any]] = Field(default_factory=dict)
    """Each external backend's options (`[index_backends.<name>]` in the TOML file, or
    `EXACTDOCS_INDEX_BACKENDS__<NAME>__<OPTION>`): its URL, index names... Keys, tokens and
    passwords come from the environment or an option ending in `_file`, never the file.
    """
    telemetry: Literal["off", "otlp"] = "off"
    """`otlp`: traces and metrics over OTLP/HTTP to the collector the standard
    `OTEL_EXPORTER_OTLP_ENDPOINT` names. Off: no telemetry SDK is set up, nothing is exported.
    """
    telemetry_query_text: bool = False
    """Keep the text of search queries in the traces (span attributes and request URLs). Off by
    default: queries can hold code, names or secrets, and traces are read by more people.
    """
    metrics: bool = False
    """Serve Prometheus metrics at `/metrics` (request, search and job metrics, LLM usage once the
    AI modes exist; no query text, library or caller), behind the Host allowlist. `serve` only;
    with `EXACTDOCS_TELEMETRY=otlp` too, the same metrics also go to the collector.
    """
    update_check: bool | None = None
    """Ask PyPI once a day for the latest stable ExactDocs release (through the outbound proxy)
    and tell operators in the web UI when it is newer. Unset: off until an operator switches it on
    in the web UI (*Overview*); set here, the web UI cannot change it. Off, nothing is asked.
    """
    metrics_token: SecretStr | None = None
    """When set, `/metrics` answers only `Authorization: Bearer <this token>` (401 otherwise).
    Unset, it needs no credentials. Surrounding whitespace and newlines are trimmed, as Prometheus
    trims its `credentials_file`; blank counts as unset.
    """
    allowed_hosts: Annotated[list[str], NoDecode] = Field(default_factory=list)
    """DNS-rebinding guard for the whole app: Host names it answers besides localhost (e.g.
    `docs.example.com`, `*.example.com`), comma-separated.
    """
    allowed_origins: Annotated[list[str], NoDecode] = Field(default_factory=list)
    """DNS-rebinding guard for the whole app: further browser origins allowed to make unsafe
    requests (e.g. `https://docs.example.com`), comma-separated.
    """
    secure_cookies: bool = False
    """Always mark the session cookie `Secure`. It already is whenever a request arrives over
    HTTPS (uvicorn reads X-Forwarded-Proto from `forwarded_allow_ips`), and whenever
    `public_url` is `https://`; set this when TLS ends at a proxy that does not forward the
    scheme and no public URL is set.
    """
    forwarded_allow_ips: str = "127.0.0.1,::1"
    """Proxies whose X-Forwarded-* headers uvicorn trusts (comma-separated IPs or `*`)."""
    http_proxy: SecretStr | None = None
    """The forward proxy of ExactDocs' outbound `http://` connections, in place of `HTTP_PROXY`
    (`http://user:password@host:port` when it needs credentials). Unset: `http_proxy`, then
    `HTTP_PROXY`, then `ALL_PROXY`."""
    https_proxy: SecretStr | None = None
    """The forward proxy of ExactDocs' outbound `https://` connections (git, model downloads,
    index backends, sign-in providers; AI providers with `ai.use_instance_proxy`), in place of
    `HTTPS_PROXY`. Unset: `https_proxy`, then `HTTPS_PROXY`, then `ALL_PROXY`."""
    no_proxy: str | None = None
    """The hosts reached without the proxy, in place of `NO_PROXY`: host names (and every name
    under them), IP addresses, CIDR ranges, `*` for all; `host:port` for one port. Loopback and
    link-local addresses never go through a proxy."""
    ca_bundle: Path | None = None
    """A PEM file of the CA certificates every outbound TLS connection trusts instead of the
    system's, git included: the company CA of a proxy that re-signs TLS. Unset: `SSL_CERT_FILE`,
    then `REQUESTS_CA_BUNDLE`, then `CURL_CA_BUNDLE`."""
    public_url: str | None = None
    """The URL people reach the server at (`https://docs.example.com`), without a path. Required
    once a sign-in provider is configured: the redirect URI registered at the provider is
    `<public_url>/api/v1/auth/<name>/callback`, never built from a request's Host."""
    auth: AuthSettings = Field(default_factory=AuthSettings)
    """Sign-in through identity providers (`[auth.providers.<name>]` in the
    `EXACTDOCS_CONFIG_FILE` TOML file, or `EXACTDOCS_AUTH__PROVIDERS__<NAME>__<FIELD>`)."""
    github_app: GitHubAppSettings | None = None
    """The GitHub App instance admins may read private repositories with, instead of a person's
    token (`[github_app]` in the TOML file, or `EXACTDOCS_GITHUB_APP__CLIENT_ID` and
    `EXACTDOCS_GITHUB_APP__PRIVATE_KEY_FILE`). Unset, or with every value blank: none."""
    usage: UsageSettings = Field(default_factory=UsageSettings)
    """Usage counts and leaderboards (`[usage]` in the TOML file, or
    `EXACTDOCS_USAGE__PEOPLE_LEADERBOARD` and `EXACTDOCS_USAGE__RETENTION_MONTHS`)."""

    mcp_oauth_provider: str | None = None
    """The sign-in provider (a name under `[auth.providers]`) MCP hosts that cannot paste an API
    token (Claude, ChatGPT) sign in through with OAuth (`EXACTDOCS_MCP_OAUTH_PROVIDER`). One only:
    an MCP client discovers a single authorization server. API tokens keep working. Its
    `client_id` also needs `<public_url>/auth/callback` among the redirect URIs registered at
    the provider; the groups must be in the ID token."""

    mcp_import_hosts: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: list(DEFAULT_MCP_IMPORT_HOSTS)
    )
    """The hosts an MCP client's `add_docs` may import from (`EXACTDOCS_MCP_IMPORT_HOSTS`),
    comma-separated, exact names: `https://` only, and only when the name resolves to public
    addresses. Empty: `add_docs` imports from no URL, only re-syncs and adds versions of
    libraries that exist."""
