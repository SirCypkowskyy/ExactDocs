"""The ingestion's tables, as the adapters query them."""

from sqlalchemy import Boolean, Column, Index, Integer, MetaData, Table, Text, text

from exactdocs.ingestion.constants._jobs import QUEUED_PUSH_SQL, UNFINISHED_JOBS_SQL

# The ingestion's tables, prefixed `ingestion_`. The schema itself is created by an Alembic
# revision in `exactdocs.bootstrap`; this is only the adapter's query-side description of it.
metadata = MetaData()
jobs = Table(
    "ingestion_jobs",
    metadata,
    Column("id", Text, primary_key=True),
    Column("kind", Text, nullable=False),
    Column("library", Text, nullable=False),
    Column("version", Text),
    Column("commit_sha", Text),
    Column("ref_kind", Text),
    Column("state", Text, nullable=False),
    Column("done", Integer, nullable=False),
    Column("total", Integer, nullable=False),
    # ponytail: a JSON list rewritten on every progress save, fine for the few files that fail;
    # a table of problems if a job may skip thousands.
    Column("problems", Text, nullable=False),
    Column("chunked", Integer, nullable=False, server_default="0"),
    Column("reused", Integer, nullable=False, server_default="0"),
    Column("parsed", Integer, nullable=False, server_default="0"),
    Column("taken", Integer, nullable=False, server_default="0"),
    Column("error", Text),
    Column("error_code", Text),  # null on rows that failed before codes were recorded
    Column("origin", Text, nullable=False, server_default="manual"),
    # UTC ISO-8601 with microseconds, so text order is time order
    Column("created_at", Text, nullable=False),
    Column("started_at", Text),
    Column("finished_at", Text),
    # Who cancelled the job and when; only `cancel` writes them (never `save`).
    Column("cancelled_by", Text),
    Column("cancelled_at", Text),
    # Who queued the job (#512): their account ID and the user name it had then; null when no
    # person did, and on the rows of jobs queued before.
    Column("created_by_id", Text),
    Column("created_by_name", Text),
    Column("created_by_via", Text),
    # A page of a library's jobs is a range of this index (see `list_page_for_library`).
    Index("ingestion_jobs_library_id", "library", "id"),
    Index("ingestion_jobs_state", "state"),
    # The job statistics count the jobs of a range of days (#512).
    Index("ingestion_jobs_created_at", "created_at"),
    # A library's unfinished jobs, newest first, without reading its finished ones (#329).
    Index(
        "ingestion_jobs_unfinished",
        "library",
        "id",
        sqlite_where=text(UNFINISHED_JOBS_SQL),
        postgresql_where=text(UNFINISHED_JOBS_SQL),
    ),
    # At most one unfinished import per (library, ref): the atomic form of "version_importing".
    Index(
        "ingestion_jobs_active_import",
        "library",
        "version",
        unique=True,
        sqlite_where=text("state IN ('queued', 'running') AND kind IN ('import', 'refresh')"),
        postgresql_where=text("state IN ('queued', 'running') AND kind IN ('import', 'refresh')"),
    ),
    # At most one queued push per (library, ref, kind): a burst of pushes coalesces (#114).
    Index(
        "ingestion_jobs_queued_push",
        "library",
        "version",
        "ref_kind",
        unique=True,
        sqlite_where=text(QUEUED_PUSH_SQL),
        postgresql_where=text(QUEUED_PUSH_SQL),
    ),
)


credentials = Table(
    "ingestion_library_credentials",
    metadata,
    Column("library", Text, primary_key=True),
    # Fernet token of `dump_credential`'s JSON; the only place a secret is ever stored.
    Column("sealed", Text, nullable=False),
    # `CredentialKind`, to find the GitHub Apps' rows without opening every one. NULL: stored
    # before an app could read a library, so a token or a deploy key.
    Column("kind", Text),
)


auto_syncs = Table(
    "ingestion_auto_syncs",
    metadata,
    Column("library", Text, primary_key=True),  # by value: the catalog's library ID
    Column("tag_pattern", Text),
    Column("keep_last", Integer, nullable=False),
    Column("interval_minutes", Integer, nullable=False),
    Column("sync_branches", Boolean, nullable=False),
    Column("checked_at", Text),  # UTC ISO-8601
    Column("last_error", Text),
    Column("revision", Text, nullable=False, server_default=""),
)


github_apps = Table(
    "ingestion_github_apps",
    metadata,
    Column("client_id", Text, primary_key=True),  # GitHub's, public
    # Fernet token of the app's JSON, its private key included, sealed under its own purpose.
    Column("sealed", Text, nullable=False),
    Column("connected_at", Text, nullable=False),  # UTC ISO-8601
)
github_app_setups = Table(
    "ingestion_github_app_setups",
    metadata,
    Column("state_hash", Text, primary_key=True),
    Column("owner", Text, nullable=False),  # who started it, hashed session included
    Column("base_url", Text, nullable=False),
    Column("created_at", Text, nullable=False),  # UTC ISO-8601
)


webhooks = Table(
    "ingestion_webhooks",
    metadata,
    Column("library", Text, primary_key=True),  # by value: the catalog's library ID
    # Fernet token of the secret, sealed under its own purpose; never logged or returned.
    Column("sealed", Text, nullable=False),
    Column("created_at", Text, nullable=False),  # UTC ISO-8601
)
webhook_deliveries = Table(
    "ingestion_webhook_deliveries",
    metadata,
    Column("library", Text, primary_key=True),
    Column("provider", Text, primary_key=True),
    Column("delivery_id", Text, primary_key=True),
    Column("received_at", Text, nullable=False),  # UTC ISO-8601, so text order is time order
    Index("ingestion_webhook_deliveries_received_at", "received_at"),
)
