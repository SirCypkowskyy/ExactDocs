"""Wiring of the ingestion domain: driven adapters in, driving ports out.

It does not pick adapters itself; the composition root (``exactdocs.bootstrap``) passes them in,
together with the job kinds it supports. ``import_job`` builds the import's handler and hook.
"""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from types import MappingProxyType
from typing import Self

from exactdocs.ingestion.constants._jobs import (
    DEFAULT_IMPORT_BATCH_FILES,
    DEFAULT_MAX_ARTICLE_BYTES,
    DEFAULT_MAX_IMAGE_BYTES,
    DEFAULT_MAX_IMAGES_BYTES,
    DEFAULT_MAX_IMPORT_BYTES,
)
from exactdocs.ingestion.constants._models import DEFAULT_GRACE_SECONDS
from exactdocs.ingestion.kinds import LIBRARY_KINDS, JobKind
from exactdocs.ingestion.module._absent._inline_steps import InlineSteps
from exactdocs.ingestion.module._absent._stores._no_credentials import NoCredentials
from exactdocs.ingestion.module._defaults import no_person, open_access
from exactdocs.ingestion.module._fallbacks import Fallbacks
from exactdocs.ingestion.module._jobs import Jobs
from exactdocs.ingestion.module._library_contents import LibraryContents
from exactdocs.ingestion.module._library_edits import LibraryEdits
from exactdocs.ingestion.module._repositories import Repositories
from exactdocs.ingestion.module._scheduling import Scheduling
from exactdocs.ingestion.module._sources import Sources
from exactdocs.ingestion.module._webhooks import Webhooks
from exactdocs.ingestion.ports.driven import (
    AccessPolicy,
    AutoSyncStore,
    Checkpoints,
    Chunker,
    ChunkIndex,
    Collector,
    CredentialVault,
    GitGateway,
    GitRemote,
    GuidancePolicy,
    ImportedTagStore,
    JobHandler,
    JobRepository,
    JobRunner,
    KnownLibraries,
    LibraryIds,
    LibraryLocks,
    LibraryLogos,
    LibrarySettingsStore,
    LibrarySources,
    LibraryTexts,
    ManualTagStore,
    MarkupConverter,
    NewLibraries,
    RecoveryHook,
    Removals,
    RenameSource,
    RepositoryFiles,
    RepositoryTree,
    Requester,
    ScheduleSwitch,
    StoredArticleSource,
    VersionCopier,
    VersionEmbedder,
    VersionPublisher,
    WebhookDeliveries,
    WebhookSecrets,
)
from exactdocs.ingestion.ports.driving import (
    AddLibrary,
    AddVersion,
    ApplySources,
    CancelJob,
    CheckRepository,
    DisableAutoSync,
    DisableWebhook,
    EnqueueJob,
    GetAutoSync,
    GetJob,
    GetJobStats,
    GetLibraryAccess,
    GetWebhook,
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
    RemoveLibrary,
    RemoveVersion,
    RunJob,
    RunNextJob,
    RunScheduledChecks,
    SetAutoSync,
    SetWebhook,
    SubmitQueuedJobs,
    SwitchSchedule,
    SyncLibrary,
    TagArticle,
    UpdateLibrarySettings,
)
from exactdocs.ingestion.use_cases import (
    CollectGarbageUseCase,
    DiscardInterruptedImportUseCase,
    ImportVersionUseCase,
    RechunkLibraryUseCase,
    ReprocessLibraryUseCase,
    RetagLibraryUseCase,
    StopOnCancel,
)
from exactdocs_kernel import Clock


@dataclass(frozen=True, slots=True, kw_only=True)
class IngestionModule:
    """The ingestion's driving ports, ready to be exposed by driving adapters."""

    add_library: AddLibrary
    """Creates a library from a git URL and queues its first import."""
    add_version: AddVersion
    """Pins another ref of a library and queues its import."""
    apply_sources: ApplySources
    """Applies a sources file library by library."""
    cancel_job: CancelJob
    """Cancels a queued or running job."""
    check_repository: CheckRepository
    """Validates a git URL and proposes a library ID, saving nothing."""
    disable_auto_sync: DisableAutoSync
    """Turns a library's scheduled check off."""
    disable_webhook: DisableWebhook
    """Forgets a library's webhook secret."""
    enqueue_job: EnqueueJob
    """Queues a job of a registered kind."""
    get_auto_sync: GetAutoSync
    """Reads a library's scheduled check."""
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

    @classmethod
    def build(
        cls,
        *,
        jobs: JobRepository,
        clock: Clock,
        remote: GitRemote,
        tree: RepositoryTree | None = None,
        library_ids: LibraryIds,
        creation_library_ids: LibraryIds | None = None,
        libraries: NewLibraries,
        sources: LibrarySources | None = None,
        removals: Removals,
        index: ChunkIndex,
        vault: CredentialVault | None = None,
        handlers: Mapping[JobKind, JobHandler] = MappingProxyType({}),
        recovery_hooks: Mapping[JobKind, RecoveryHook] = MappingProxyType({}),
        runner: JobRunner | None = None,
        manual_tags: ManualTagStore | None = None,
        tag_locks: LibraryLocks | None = None,
        settings_locks: LibraryLocks | None = None,
        auto_syncs: AutoSyncStore | None = None,
        schedule_switch: ScheduleSwitch | None = None,
        settings: LibrarySettingsStore | None = None,
        texts: LibraryTexts | None = None,
        embedder: VersionEmbedder | None = None,
        checkpoints: Checkpoints | None = None,
        known_libraries: KnownLibraries | None = None,
        webhooks: WebhookSecrets | None = None,
        webhook_deliveries: WebhookDeliveries | None = None,
        wrap_handler: Callable[[JobKind, JobHandler], JobHandler] | None = None,
        access: AccessPolicy = open_access,
        requester: Requester = no_person,
    ) -> Self:
        """Assemble the use cases around the given driven adapters.

        Pass the tag locks from ``import_job`` so manual tags and activation take turns.
        Settings edits use a separate set of locks. Scheduled checks run while at least
        one library has a schedule. The module always registers the push handler, which
        syncs a branch or checks for auto-imports after a tag. Jobs that store chunks
        enqueue embedding when configured, one durable step per batch.

        Args:
            jobs: Where jobs are stored.
            clock: Tells the time.
            remote: Lists a repository's refs.
            tree: Lists files and reads context7.json on add. None disables git previews.
            library_ids: Tells which library IDs are taken.
            creation_library_ids: Creation-authorized ID probe; defaults to library_ids.
            libraries: Where new libraries go.
            sources: Where a library's articles come from; None: no library is known.
            removals: Removes versions and libraries from the catalog.
            index: Where chunks are stored and searched.
            vault: Where credentials are kept; None: only public repositories work.
            handlers: What runs each job kind.
            recovery_hooks: What cleans up after an interrupted job, by kind.
            runner: What runs queued jobs; None: they wait for ``run_next_job``.
            manual_tags: Where manual tags are kept; None: no library can be tagged.
            tag_locks: The locks ``import_job`` got; required with ``manual_tags``.
            settings_locks: Order the settings edits of one library.
            auto_syncs: Where the scheduled checks are kept.
            schedule_switch: Turns the tick on or off.
            settings: Where edited settings are stored; None: no library can be edited.
            texts: Where a library's title and description are stored; None: none can be.
            embedder: Embeds versions; None: no ``embed`` job.
            checkpoints: Makes the ``embed`` job's batches durable steps.
            known_libraries: Lists the libraries, for a sources file; None: none is known.
            webhooks: Where webhook secrets are kept; None: no library can have one.
            webhook_deliveries: Where deliveries are remembered; None: none is.
            wrap_handler: Wraps the ``push`` handler, given its kind; None: it runs as built.
            access: Library roles: what the caller may do with a library; everything without it.
            requester: Names the person whose request queues a job (``created_by``); without
                it no job names a person.

        Returns:
            The module.

        Raises:
            TypeError: ``manual_tags`` without ``tag_locks``, or ``settings`` without the
                ``reprocess``, ``rechunk`` and ``retag`` handlers.
        """
        if manual_tags is not None and tag_locks is None:
            message = "manual_tags needs the tag_locks given to import_job"
            raise TypeError(message)
        if settings is not None and not handlers.keys() >= LIBRARY_KINDS:
            message = "settings needs the reprocess, rechunk and retag handlers of import_job"
            raise TypeError(message)
        shared = Fallbacks.build(
            sources=sources,
            vault=vault,
            auto_syncs=auto_syncs,
            schedule_switch=schedule_switch,
            runner=runner,
            webhooks=webhooks,
            deliveries=webhook_deliveries,
        )
        queue = Jobs.build(
            jobs=jobs,
            clock=clock,
            fallbacks=shared,
            handlers=handlers,
            hooks=recovery_hooks,
            requester=requester,
            embedder=embedder,
            checkpoints=checkpoints,
            access=access,
        )
        enqueue_job = queue.running.enqueue_job
        edits = LibraryEdits.build(
            remote=remote,
            fallbacks=shared,
            jobs=jobs,
            clock=clock,
            enqueue_job=enqueue_job,
            access=access,
            requester=requester,
            library_ids=library_ids,
            creation_library_ids=creation_library_ids,
            libraries=libraries,
            tree=tree,
            settings=settings,
            settings_locks=settings_locks,
        )
        contents = LibraryContents.build(
            jobs=jobs,
            removals=removals,
            index=index,
            enqueue_job=enqueue_job,
            fallbacks=shared,
            access=access,
            manual_tags=manual_tags,
            tag_locks=tag_locks,
        )
        scheduling = Scheduling.build(
            fallbacks=shared,
            remote=remote,
            jobs=jobs,
            clock=clock,
            enqueue_job=enqueue_job,
            access=access,
            sync_library=edits.sync_library,
            remove_version=contents.remove_version,
            wrap_handler=wrap_handler,
        )
        queue.handlers[JobKind.PUSH] = scheduling.push
        repositories = Repositories.build(remote=remote, library_ids=library_ids, tree=tree)
        hooks = Webhooks.build(fallbacks=shared, clock=clock, enqueue_job=enqueue_job)
        files = Sources.build(
            known_libraries=known_libraries,
            fallbacks=shared,
            jobs=jobs,
            texts=texts,
            edits=edits,
            contents=contents,
            scheduling=scheduling,
        )
        return cls(
            add_library=edits.add_library,
            add_version=edits.add_version,
            apply_sources=files.apply_sources,
            cancel_job=queue.reads.cancel_job,
            check_repository=repositories.check_repository,
            disable_auto_sync=scheduling.disable_auto_sync,
            disable_webhook=hooks.disable_webhook,
            enqueue_job=enqueue_job,
            get_auto_sync=scheduling.get_auto_sync,
            get_job=queue.reads.get_job,
            get_job_stats=queue.reads.get_job_stats,
            get_library_access=edits.get_library_access,
            get_webhook=hooks.get_webhook,
            list_latest_jobs=queue.reads.list_latest_jobs,
            list_jobs=queue.reads.list_jobs,
            list_libraries_in_sync_states=queue.reads.list_libraries_in_sync_states,
            list_library_jobs=queue.reads.list_library_jobs,
            list_repository_refs=repositories.list_repository_refs,
            plan_sources=files.plan_sources,
            preview_repository=repositories.preview_repository,
            queue_embedding=queue.embedding.queue_embedding,
            receive_webhook=hooks.receive_webhook,
            recover_jobs=queue.running.recover_jobs,
            reimport_version=edits.reimport_version,
            remove_library=contents.remove_library,
            remove_version=contents.remove_version,
            run_job=queue.running.run_job,
            run_next_job=queue.running.run_next_job,
            run_scheduled_checks=scheduling.run_scheduled_checks,
            set_auto_sync=scheduling.set_auto_sync,
            set_webhook=hooks.set_webhook,
            submit_queued_jobs=queue.running.submit_queued_jobs,
            switch_schedule=scheduling.switch_schedule,
            sync_library=edits.sync_library,
            tag_article=contents.tag_article,
            update_library_settings=edits.update_library_settings,
        )


def import_job(
    *,
    gateway: GitGateway,
    chunker: Chunker,
    sources: LibrarySources,
    versions: VersionPublisher,
    index: ChunkIndex,
    vault: CredentialVault | None = None,
    max_article_bytes: int = DEFAULT_MAX_ARTICLE_BYTES,
    max_import_bytes: int = DEFAULT_MAX_IMPORT_BYTES,
    renames: RenameSource | None = None,
    stored: StoredArticleSource | None = None,
    max_image_bytes: int = DEFAULT_MAX_IMAGE_BYTES,
    max_images_bytes: int = DEFAULT_MAX_IMAGES_BYTES,
    tag_locks: LibraryLocks,
    imported_tags: ImportedTagStore,
    copier: VersionCopier,
    checkpoints: Checkpoints | None = None,
    batch_files: int = DEFAULT_IMPORT_BATCH_FILES,
    guidance: GuidancePolicy | None = None,
    files: RepositoryFiles | None = None,
    converters: Sequence[MarkupConverter] = (),
    logos: LibraryLogos | None = None,
) -> tuple[Mapping[JobKind, JobHandler], Mapping[JobKind, RecoveryHook]]:
    """Return the ``handlers`` and ``recovery_hooks`` that make the module import versions.

    Pass the same ``tag_locks`` to ``IngestionModule.build`` (see ``TagArticleUseCase``).
    The handlers re-process a library after a settings edit too: ``reprocess`` re-imports every
    version; ``rechunk`` re-chunks (and re-tags) the copies ``copier`` makes of what each
    version serves; ``retag`` re-tags them from what ``imported_tags`` has stored.
    ``stored`` lets an import take the files earlier imports stored instead of parsing them.
    ``checkpoints`` makes the import's steps durable (one per ``batch_files`` files parsed and
    chunked); without it an interrupted import starts over. ``guidance`` says which libraries
    keep their ``AGENTS.md`` / ``CLAUDE.md`` files with each version (RET-08), read with
    ``files``; without both none do. ``converters`` write reStructuredText and AsciiDoc articles
    as Markdown; an article none takes is skipped. ``logos`` keeps the default version's logo
    (#504), read with ``files``; without both none is looked for.

    Args:
        gateway: Fetches a commit's files.
        chunker: Cuts articles into chunks.
        sources: Where a library's articles come from.
        versions: Publishes versions into the catalog.
        index: Where chunks are stored and searched.
        vault: Where credentials are kept; None: only public repositories work.
        max_article_bytes: The most bytes one article may have.
        max_import_bytes: The most bytes of text one import may take.
        renames: Tells which files git sees as renamed; None: no renames are followed.
        stored: What earlier imports stored; None: every file is parsed.
        max_image_bytes: The most bytes one image may have.
        max_images_bytes: The most bytes a version's images may add up to.
        tag_locks: Lets tagging and an import's activation take turns.
        imported_tags: The imported tags of what a version serves, for ``retag``.
        copier: Copies what a version serves, for ``rechunk``.
        checkpoints: Makes the import's steps durable.
        batch_files: Files parsed and chunked per durable step.
        guidance: Which libraries keep their instruction files.
        files: Reads the instruction files.
        converters: Write articles in other markups as Markdown, by file suffix.
        logos: Keeps the logo of a library's default version.

    Returns:
        The handlers and the recovery hooks, by job kind.
    """
    importer = ImportVersionUseCase(
        gateway=gateway,
        chunker=chunker,
        sources=sources,
        versions=versions,
        index=index,
        vault=vault or NoCredentials(),
        max_article_bytes=max_article_bytes,
        max_import_bytes=max_import_bytes,
        renames=renames,
        stored=stored,
        max_image_bytes=max_image_bytes,
        max_images_bytes=max_images_bytes,
        batch_files=batch_files,
        tag_locks=tag_locks,
        guidance=guidance,
        files=files,
        converters=converters,
        logos=logos,
    )
    # A cancelled job stops before its next step; each step leaves nothing half done.
    importer = replace(importer, checkpoints=StopOnCancel(inner=checkpoints or InlineSteps()))
    refresher = replace(importer, refresh=True)
    hook = DiscardInterruptedImportUseCase(versions=versions, index=index)
    steps = importer.checkpoints
    # One durable step per version: the re-import inside it records none of its own.
    inline = replace(refresher, checkpoints=InlineSteps())
    handlers: dict[JobKind, JobHandler] = {
        JobKind.IMPORT: importer,
        JobKind.REFRESH: refresher,
        JobKind.REPROCESS: ReprocessLibraryUseCase(
            sources=sources, importer=inline, checkpoints=steps
        ),
        JobKind.RECHUNK: RechunkLibraryUseCase(
            sources=sources,
            copier=copier,
            chunker=chunker,
            tags=imported_tags,
            versions=versions,
            index=index,
            tag_locks=tag_locks,
            importer=inline,
            checkpoints=steps,
        ),
        JobKind.RETAG: RetagLibraryUseCase(
            sources=sources, tags=imported_tags, index=index, tag_locks=tag_locks, checkpoints=steps
        ),
    }
    # A re-tag writes each version in one transaction and is safe to redo: nothing to clean up.
    hooks = {
        JobKind.IMPORT: hook,
        JobKind.REFRESH: hook,
        JobKind.REPROCESS: hook,
        JobKind.RECHUNK: hook,
    }
    return handlers, hooks


def collect_job(
    *, collectors: Sequence[Collector], grace_seconds: int = DEFAULT_GRACE_SECONDS
) -> Mapping[JobKind, JobHandler]:
    """Return the ``handlers`` entry that makes the module free unused content, in this order.

    Args:
        collectors: What frees what each domain no longer needs, run in order.
        grace_seconds: How long something stays after it became unused.

    Returns:
        The ``collect`` handler.
    """
    return {
        JobKind.COLLECT: CollectGarbageUseCase(collectors=collectors, grace_seconds=grace_seconds)
    }
