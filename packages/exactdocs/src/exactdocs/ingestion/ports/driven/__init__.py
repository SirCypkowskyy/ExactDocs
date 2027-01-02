"""Driven (secondary) ports of ingestion: what it needs from git, storage and other domains.

Each module holds the ports of one topic; import them from this package.

- ``_executors``: executor slots, and the jobs live in any process.
- ``_imports``: what an import runs with: git's files, the chunker, its handler, steps and locks.
- ``_jobs``: where jobs are stored, who queues and sees them, what runs them, and the
  scheduled checks.
- ``_libraries``: what ingestion asks of the catalog about libraries: IDs, settings, texts, tags,
  removal.
- ``_markup``: converting other markups to Markdown, and reading the README.
- ``_repositories``: the repository a library follows: refs, files, source, credential and the
  GitHub App.
- ``_secrets``: webhook secrets and deliveries, and the box that seals what is stored.
- ``_stored_jobs``: reading stored jobs, and what a running one reports.
- ``_versions``: what the catalog and retrieval store of a version: files, tags and chunks.
"""

from exactdocs.ingestion.kinds import JobKind  # importable here before the split too
from exactdocs.ingestion.ports.driven._executors import ExecutorSlots, LiveJobs
from exactdocs.ingestion.ports.driven._imports import (
    Checkpoints,
    Chunker,
    GitGateway,
    GitPorts,
    JobHandler,
    LibraryLocks,
    RecoveryHook,
    RenameSource,
    RepositoryFiles,
)
from exactdocs.ingestion.ports.driven._jobs import (
    AccessPolicy,
    AutoSyncStore,
    JobRepository,
    JobRunner,
    Requester,
    ScheduleSwitch,
    VersionEmbedder,
)
from exactdocs.ingestion.ports.driven._libraries import (
    GuidancePolicy,
    KnownLibraries,
    LibraryIds,
    LibraryLogos,
    LibrarySettingsStore,
    LibraryTexts,
    ManualTagStore,
    NewLibraries,
    Removals,
)
from exactdocs.ingestion.ports.driven._markup import (
    IncludedFiles,
    IncludeExpander,
    MarkupConverter,
    MarkupIndexer,
    ReadmeParser,
)
from exactdocs.ingestion.ports.driven._repositories import (
    CredentialVault,
    GitHubApp,
    GitRemote,
    LibrarySources,
    RepositoryTree,
)
from exactdocs.ingestion.ports.driven._secrets import (
    AppTakeovers,
    GitHubAppRegistrar,
    GitHubAppStore,
    SecretBox,
    WebhookDeliveries,
    WebhookSecrets,
)
from exactdocs.ingestion.ports.driven._stored_jobs import JobProgress
from exactdocs.ingestion.ports.driven._versions import (
    ChunkIndex,
    Collector,
    ImportedTagStore,
    StoredArticleSource,
    VersionCopier,
    VersionPublisher,
)

__all__ = [
    "AccessPolicy",
    "AppTakeovers",
    "AutoSyncStore",
    "Checkpoints",
    "ChunkIndex",
    "Chunker",
    "Collector",
    "CredentialVault",
    "ExecutorSlots",
    "GitGateway",
    "GitHubApp",
    "GitHubAppRegistrar",
    "GitHubAppStore",
    "GitPorts",
    "GitRemote",
    "GuidancePolicy",
    "ImportedTagStore",
    "IncludeExpander",
    "IncludedFiles",
    "JobHandler",
    "JobKind",
    "JobProgress",
    "JobRepository",
    "JobRunner",
    "KnownLibraries",
    "LibraryIds",
    "LibraryLocks",
    "LibraryLogos",
    "LibrarySettingsStore",
    "LibrarySources",
    "LibraryTexts",
    "LiveJobs",
    "ManualTagStore",
    "MarkupConverter",
    "MarkupIndexer",
    "NewLibraries",
    "ReadmeParser",
    "RecoveryHook",
    "Removals",
    "RenameSource",
    "RepositoryFiles",
    "RepositoryTree",
    "Requester",
    "ScheduleSwitch",
    "SecretBox",
    "StoredArticleSource",
    "VersionCopier",
    "VersionEmbedder",
    "VersionPublisher",
    "WebhookDeliveries",
    "WebhookSecrets",
]
