"""Driving (primary) ports of ingestion: what the outside world may ask it to do.

Each module holds the ports of one kind of caller; import them from this package. The builders
of the REST API and of the MCP server stay within their number of origins that way.

- ``_libraries``: libraries and their jobs, as the REST API and the MCP tools ask for them.
- ``_repositories``: looking at a repository before it is added, and the sources file, for the
  REST API.
- ``_triggers``: what starts a sync without a person: a library's scheduled check and its webhook.
- ``_work``: what the job worker, other domains and ingestion's own jobs and schedules ask.
"""

from exactdocs.ingestion.ports.driving._github_app import (
    CheckAppInstallation,
    ConnectGitHubApp,
    FinishGitHubAppSetup,
    GetLibraryInstallationPage,
    ListAppRepositories,
    ListGitHubApps,
    RemoveGitHubApp,
    StartGitHubAppSetup,
)
from exactdocs.ingestion.ports.driving._libraries import (
    AddLibrary,
    AddVersion,
    CancelJob,
    GetJob,
    GetJobStats,
    GetLibraryAccess,
    ListJobs,
    ListLatestJobs,
    ListLibraryJobs,
    ReimportVersion,
    ReplaceCredential,
    SyncLibrary,
    TagArticle,
    UpdateLibrarySettings,
)
from exactdocs.ingestion.ports.driving._repositories import (
    ApplySources,
    CheckRepository,
    ListRepositoryRefs,
    PlanSources,
    PreviewRepository,
)
from exactdocs.ingestion.ports.driving._triggers import (
    DisableAutoSync,
    DisableWebhook,
    GetAutoSync,
    GetWebhook,
    ReceiveWebhook,
    SetAutoSync,
    SetWebhook,
)
from exactdocs.ingestion.ports.driving._work import (
    EnqueueJob,
    ListLibrariesInSyncStates,
    QueueEmbedding,
    RecoverJobs,
    RemoveLibrary,
    RemoveVersion,
    RunJob,
    RunNextJob,
    RunScheduledChecks,
    SubmitQueuedJobs,
    SwitchSchedule,
    SyncLibraryFromRefs,
)

__all__ = [
    "AddLibrary",
    "AddVersion",
    "ApplySources",
    "CancelJob",
    "CheckAppInstallation",
    "CheckRepository",
    "ConnectGitHubApp",
    "DisableAutoSync",
    "DisableWebhook",
    "EnqueueJob",
    "FinishGitHubAppSetup",
    "GetAutoSync",
    "GetJob",
    "GetJobStats",
    "GetLibraryAccess",
    "GetLibraryInstallationPage",
    "GetWebhook",
    "ListAppRepositories",
    "ListGitHubApps",
    "ListJobs",
    "ListLatestJobs",
    "ListLibrariesInSyncStates",
    "ListLibraryJobs",
    "ListRepositoryRefs",
    "PlanSources",
    "PreviewRepository",
    "QueueEmbedding",
    "ReceiveWebhook",
    "RecoverJobs",
    "ReimportVersion",
    "RemoveGitHubApp",
    "RemoveLibrary",
    "RemoveVersion",
    "ReplaceCredential",
    "RunJob",
    "RunNextJob",
    "RunScheduledChecks",
    "SetAutoSync",
    "SetWebhook",
    "StartGitHubAppSetup",
    "SubmitQueuedJobs",
    "SwitchSchedule",
    "SyncLibrary",
    "SyncLibraryFromRefs",
    "TagArticle",
    "UpdateLibrarySettings",
]
