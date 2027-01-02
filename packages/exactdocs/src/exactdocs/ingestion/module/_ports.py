"""``IngestionPorts``: the ingestion's driving ports, the fields of ``IngestionModule``."""

from dataclasses import dataclass

from exactdocs.ingestion.ports.driving import (
    AddLibrary,
    AddVersion,
    ApplySources,
    CancelJob,
    CheckAppInstallation,
    CheckRepository,
    ConnectGitHubApp,
    DisableAutoSync,
    DisableWebhook,
    EnqueueJob,
    FinishGitHubAppSetup,
    GetAutoSync,
    GetJob,
    GetJobStats,
    GetLibraryAccess,
    GetLibraryInstallationPage,
    GetWebhook,
    ListAppRepositories,
    ListGitHubApps,
    ListJobs,
    ListLatestJobs,
    ListLibrariesInSyncStates,
    ListLibraryJobs,
    ListRepositoryRefs,
    PlanSources,
    PreviewRepository,
    QueueEmbedding,
    ReceiveWebhook,
    RecoverJobs,
    ReimportVersion,
    RemoveGitHubApp,
    RemoveLibrary,
    RemoveVersion,
    ReplaceCredential,
    RunJob,
    RunNextJob,
    RunScheduledChecks,
    SetAutoSync,
    SetWebhook,
    StartGitHubAppSetup,
    SubmitQueuedJobs,
    SwitchSchedule,
    SyncLibrary,
    TagArticle,
    UpdateLibrarySettings,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class IngestionPorts:
    """The ingestion's driving ports, ready to be exposed by driving adapters."""

    add_library: AddLibrary
    """Creates a library from a git URL and queues its first import."""
    add_version: AddVersion
    """Pins another ref of a library and queues its import."""
    apply_sources: ApplySources
    """Applies a sources file library by library."""
    cancel_job: CancelJob
    """Cancels a queued or running job."""
    check_app_installation: CheckAppInstallation
    """Says which GitHub App a repository can be read with."""
    check_repository: CheckRepository
    """Validates a git URL and proposes a library ID, saving nothing."""
    connect_github_app: ConnectGitHubApp
    """Stores an app that exists on GitHub as the instance's."""
    disable_auto_sync: DisableAutoSync
    """Turns a library's scheduled check off."""
    disable_webhook: DisableWebhook
    """Forgets a library's webhook secret."""
    enqueue_job: EnqueueJob
    """Queues a job of a registered kind."""
    finish_github_app_setup: FinishGitHubAppSetup
    """Stores the app GitHub just created."""
    get_auto_sync: GetAutoSync
    """Reads a library's scheduled check."""
    get_library_installation_page: GetLibraryInstallationPage
    """Finds the page where the GitHub App of a library is installed."""
    list_github_apps: ListGitHubApps
    """Lists the instance's GitHub Apps."""
    list_app_repositories: ListAppRepositories
    """Lists the repositories a GitHub App reads."""
    get_job: GetJob
    """Reads one job."""
    get_library_access: GetLibraryAccess
    """Says whether a library has a stored credential."""
    get_webhook: GetWebhook
    """Says whether a library's webhook is on."""
    list_latest_jobs: ListLatestJobs
    """Lists the newest job of every (library, version)."""
    get_job_stats: GetJobStats
    """Counts the jobs queued per UTC day, by state and by kind."""
    list_jobs: ListJobs
    """Lists a page of the jobs of every readable library."""
    list_libraries_in_sync_states: ListLibrariesInSyncStates
    """Names the readable libraries whose latest sync is in given states."""
    list_library_jobs: ListLibraryJobs
    """Lists a page of a library's jobs."""
    list_repository_refs: ListRepositoryRefs
    """Lists a repository's branches and tags."""
    plan_sources: PlanSources
    """Compares a sources file with the instance, writing nothing."""
    preview_repository: PreviewRepository
    """Lists the files an import would take, importing nothing."""
    queue_embedding: QueueEmbedding
    """Queues the ``embed`` jobs of the versions not fully embedded."""
    receive_webhook: ReceiveWebhook
    """Verifies a forge's push delivery and queues its ``push`` jobs."""
    recover_jobs: RecoverJobs
    """On start: cleans up after interrupted jobs and hands the queued ones to the runner."""
    reimport_version: ReimportVersion
    """Re-imports a tag version that moved upstream."""
    replace_credential: ReplaceCredential
    """Reads a library's repository with another credential from now on."""
    remove_github_app: RemoveGitHubApp
    """Forgets the GitHub App connected in the web UI."""
    remove_library: RemoveLibrary
    """Removes a library and its versions, and queues the job that frees their content."""
    remove_version: RemoveVersion
    """Removes a version, and queues the job that frees its content."""
    run_job: RunJob
    """Runs one job to its end."""
    run_next_job: RunNextJob
    """Runs the next job that may run, if any."""
    run_scheduled_checks: RunScheduledChecks
    """Runs one tick of the scheduled checks."""
    set_auto_sync: SetAutoSync
    """Turns a library's scheduled check on, or changes it."""
    set_webhook: SetWebhook
    """Creates or rotates a library's webhook secret."""
    start_github_app_setup: StartGitHubAppSetup
    """Begins creating an app on GitHub."""
    submit_queued_jobs: SubmitQueuedJobs
    """Hands every queued job to the runner again."""
    switch_schedule: SwitchSchedule
    """Turns the tick on while any library has a schedule, off otherwise."""
    sync_library: SyncLibrary
    """Re-syncs a library's branch versions."""
    tag_article: TagArticle
    """Sets the manual tags of an article path for every version of its library."""
    update_library_settings: UpdateLibrarySettings
    """Replaces a library's paths, tag rules and chunking and re-processes its versions."""
