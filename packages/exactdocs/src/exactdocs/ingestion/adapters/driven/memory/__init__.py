"""The ingestion's driven ports in memory. For tests."""

from exactdocs.ingestion.adapters.driven.memory._auto_syncs import InMemoryAutoSyncStore
from exactdocs.ingestion.adapters.driven.memory._checkpoints import InMemoryCheckpoints
from exactdocs.ingestion.adapters.driven.memory._credentials import InMemoryCredentialVault
from exactdocs.ingestion.adapters.driven.memory._github_app import InMemoryGitHubAppStore
from exactdocs.ingestion.adapters.driven.memory._jobs import InMemoryJobRepository
from exactdocs.ingestion.adapters.driven.memory._sources import InMemoryLibrarySources
from exactdocs.ingestion.adapters.driven.memory._stand_ins import (
    NoCopier,
    NoIndex,
    NoRemovals,
    NoStoredTags,
)
from exactdocs.ingestion.adapters.driven.memory._webhook_deliveries import InMemoryWebhookDeliveries
from exactdocs.ingestion.adapters.driven.memory._webhook_secrets import InMemoryWebhookSecrets

__all__ = [
    "InMemoryAutoSyncStore",
    "InMemoryCheckpoints",
    "InMemoryCredentialVault",
    "InMemoryGitHubAppStore",
    "InMemoryJobRepository",
    "InMemoryLibrarySources",
    "InMemoryWebhookDeliveries",
    "InMemoryWebhookSecrets",
    "NoCopier",
    "NoIndex",
    "NoRemovals",
    "NoStoredTags",
]
