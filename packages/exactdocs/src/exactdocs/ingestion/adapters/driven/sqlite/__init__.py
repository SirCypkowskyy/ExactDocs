"""The ingestion's driven adapters on SQLAlchemy Core, for SQLite and PostgreSQL alike.

``_tables`` describes the tables, ``_rows`` converts what they hold, and ``_jobs`` is the job
repository.
"""

from exactdocs.ingestion.adapters.driven.sqlite._auto_syncs import SqliteAutoSyncStore
from exactdocs.ingestion.adapters.driven.sqlite._credentials import SqliteCredentialVault
from exactdocs.ingestion.adapters.driven.sqlite._github_app import SqliteGitHubAppStore
from exactdocs.ingestion.adapters.driven.sqlite._jobs import SqliteJobRepository
from exactdocs.ingestion.adapters.driven.sqlite._tables import jobs
from exactdocs.ingestion.adapters.driven.sqlite._webhook_deliveries import SqliteWebhookDeliveries
from exactdocs.ingestion.adapters.driven.sqlite._webhook_secrets import SqliteWebhookSecrets

__all__ = [
    "SqliteAutoSyncStore",
    "SqliteCredentialVault",
    "SqliteGitHubAppStore",
    "SqliteJobRepository",
    "SqliteWebhookDeliveries",
    "SqliteWebhookSecrets",
    "jobs",
]
