"""The server's own settings, the first part of Settings."""

from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

from exactdocs.bootstrap.settings._files import default_data_dir
from exactdocs.ingestion.constants import MAX_FETCH_BYTES, MAX_FETCH_FILES, MAX_TREE_LISTING_BYTES


class InstanceSettings(BaseSettings):
    """The server's own settings: where it listens and keeps data, its limits and keys."""

    model_config = SettingsConfigDict(
        use_attribute_docstrings=True,
        env_prefix="EXACTDOCS_",
        # `EXACTDOCS_AI__MODE` is `ai.mode`, as the `ai` section of the decision record wants.
        env_nested_delimiter="__",
        env_file=".env",
        extra="ignore",
        hide_input_in_errors=True,
    )

    host: str = "127.0.0.1"
    """The address `serve` listens on."""
    port: int = 3000
    """The port `serve` listens on."""
    data_dir: Path = Field(default_factory=default_data_dir)
    """Where the instance keeps its data: the SQLite database, the secret key file, local models.
    Docker sets `/data`; `uvx` uses the platform user-data directory.
    """
    database_url: str | None = None
    """Overrides the SQLite file in the data directory: another SQLite file
    (`sqlite:////srv/exactdocs.db`) or a PostgreSQL database
    (`postgresql+psycopg://user:password@host:5432/exactdocs`, `postgresql://` means the same),
    or a libSQL server (`libsql://host?authToken=...`, the `libsql-database` extra).
    Several server processes can share a PostgreSQL database or a libSQL server; a SQLite file
    has one server.
    """
    models_dir: Path | None = None
    """Where local models live (`exactdocs models pull` writes them, `local` profiles read them;
    default `<data dir>/models`). Nothing is ever downloaded at run time: a model that is not here
    turns its role off at start. The `-local` image sets it to its read-only
    `/opt/exactdocs/models`.
    """
    dbos_system_schema: str = Field(default="dbos", pattern=r"^[a-z_][a-z0-9_]{0,62}$")
    """PostgreSQL only: the schema of the same database where DBOS keeps its workflows and their
    steps (SQLite keeps them in `<data dir>/jobs.sqlite`). ExactDocs never needs a second database.
    """
    max_article_bytes: int = Field(default=2 * 2**20, ge=1)
    """Article files above this many bytes are skipped by an import, unread."""
    max_import_bytes: int = Field(default=256 * 2**20, ge=1)
    """An import fails when its selected articles add up to more bytes than this (they are held
    in memory, several times over, until stored).
    """
    max_tree_listing_bytes: int = Field(default=MAX_TREE_LISTING_BYTES, ge=1)
    """A preview fails with `repository_too_large` when the repository's file list
    (`git ls-tree -r`) is longer than this many bytes. A preview holds the list and the paths
    parsed from it, up to about twice this much memory, and two previews run at once: up to
    about four times this per server process.
    """
    max_fetch_files: int = Field(default=MAX_FETCH_FILES, ge=1)
    """A fetch fails with `repository_too_large` when its folder (`.git` and the checked-out
    files) holds more files than this.
    """
    max_fetch_bytes: int = Field(default=MAX_FETCH_BYTES, ge=1)
    """A fetch fails with `repository_too_large` when its folder (`.git` and the checked-out
    files) holds more bytes than this. Two import fetches and two preview fetches may run at
    once, each watched at this limit: up to four times this much disk per server process
    (previews fetch no file contents, so theirs stay small in practice).
    """
    import_batch_files: int = Field(default=100, ge=1)
    """An import parses and chunks this many files per durable step: an import interrupted by a
    crash or a restart resumes after the last step it completed.
    """
    job_poll_seconds: float = Field(default=1.0, gt=0, le=60)
    """How often the job worker looks for a queued job to start; an idle server polls no more
    often than this. Tests lower it.
    """
    auto_sync_schedule: str = "0 * * * * *"
    """When the scheduled check ticks (a DBOS cron expression, seconds first): each tick checks
    the libraries whose own interval is up (new tags imported, branches re-synced). Tests tick
    every second.
    """
    max_image_bytes: int = Field(default=2 * 2**20, ge=1)
    """An image an article references above this many bytes is skipped unread."""
    max_images_bytes: int = Field(default=32 * 2**20, ge=1)
    """A version keeps images until they add up to this many bytes (they are held in memory and
    in the database, about 8 times over at the peak); later ones are skipped and listed as
    problems.
    """
    secret_key: SecretStr | None = None
    """Encrypts the stored tokens and deploy keys of private repositories. It must be random and
    at least `MIN_SECRET_KEY_LENGTH` characters long (`openssl rand -base64 32` is). Unset: a
    random key is generated into `<data dir>/secret.key` (mode 0600) on first run. Without the
    key the credentials cannot be read: libraries keep serving their docs and ask for the token
    again (`credentials_required`).
    """
    secret_key_previous: SecretStr | None = None
    """The key that was `secret_key` before a rotation: credentials sealed with it still open,
    and are sealed with the new key when they are next saved. Remove it once they were all
    re-sent.
    """
    query_docs_token_budget: int | None = Field(default=None, ge=500)
    """One whole `query-docs` payload, notice included, in tokens counted as characters / 4. That
    undercounts for CJK text and dense code. At least 500: the notice alone is ~100 tokens. Unset:
    1,000 when a reranker reordered the chunks, else 3,000 (#734; 10,000 before), and the best
    chunk is whole even past it, up to an answer of 10,000 tokens.
    """
