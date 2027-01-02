"""Wiring of the ingestion domain: driven adapters in, driving ports out.

It does not pick adapters itself; the composition root (``exactdocs.bootstrap``) passes them in,
together with the job kinds it supports. ``IngestionModule.build`` returns the driving ports of
``IngestionPorts``; ``import_job`` (in ``_jobs``) builds the import's handler and hook.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Self

from exactdocs.ingestion.kinds import LIBRARY_KINDS, JobKind
from exactdocs.ingestion.module._absent._fallbacks import Fallbacks
from exactdocs.ingestion.module._defaults import no_person, open_access
from exactdocs.ingestion.module._inputs import SecretStores
from exactdocs.ingestion.module._jobs import Jobs
from exactdocs.ingestion.module._library_contents import LibraryContents
from exactdocs.ingestion.module._library_edits import LibraryEdits
from exactdocs.ingestion.module._ports import IngestionPorts
from exactdocs.ingestion.module._remote import Remote
from exactdocs.ingestion.module._sources import Sources
from exactdocs.ingestion.ports.driven import (
    AccessPolicy,
    AutoSyncStore,
    Checkpoints,
    ChunkIndex,
    GitRemote,
    JobHandler,
    JobRepository,
    JobRunner,
    KnownLibraries,
    LibraryIds,
    LibraryLocks,
    LibrarySettingsStore,
    LibrarySources,
    LibraryTexts,
    ManualTagStore,
    NewLibraries,
    RecoveryHook,
    Removals,
    RepositoryTree,
    Requester,
    ScheduleSwitch,
    VersionEmbedder,
)
from exactdocs_kernel import Clock


@dataclass(frozen=True, slots=True, kw_only=True)
class IngestionModule(IngestionPorts):
    """The ingestion's driving ports (``IngestionPorts``) and ``build``, which wires them.

    Driving adapters take the ports; ``build`` assembles them around the driven adapters.
    """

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
        secrets: SecretStores | None = None,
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
            secrets: Where credentials, webhook secrets and deliveries are kept, and the GitHub
                App; None, or one left out: what needs it is refused or not remembered.
            handlers: What runs each job kind.
            recovery_hooks: What cleans up after an interrupted job, by kind.
            runner: What runs queued jobs; None: they wait for ``run_next_job``.
            manual_tags: Where manual tags are kept; None: no library can be tagged.
            tag_locks: The locks ``import_job`` got; required with ``manual_tags``.
            settings_locks: Order the settings edits, new credentials and removal of one library.
            auto_syncs: Where the scheduled checks are kept.
            schedule_switch: Turns the tick on or off.
            settings: Where edited settings are stored; None: no library can be edited.
            texts: Where a library's title and description are stored; None: none can be.
            embedder: Embeds versions; None: no ``embed`` job.
            checkpoints: Makes the ``embed`` job's batches durable steps.
            known_libraries: Lists the libraries, for a sources file and what an app reads; None:
                none is known.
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
        stores = secrets or SecretStores()
        shared = Fallbacks.build(
            sources=sources,
            known_libraries=known_libraries,
            vault=stores.vault,
            github_app=stores.github_app,
            auto_syncs=auto_syncs,
            schedule_switch=schedule_switch,
            runner=runner,
            webhooks=stores.webhooks,
            deliveries=stores.deliveries,
            library_locks=settings_locks,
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
        following = Remote.build(
            fallbacks=shared,
            stores=stores,
            remote=remote,
            tree=tree,
            library_ids=library_ids,
            jobs=jobs,
            clock=clock,
            enqueue_job=enqueue_job,
            access=access,
            sync_library=edits.sync_library,
            remove_version=contents.remove_version,
            wrap_handler=wrap_handler,
        )
        scheduling, repositories = following.scheduling, following.repositories
        hooks, app = following.webhooks, following.github_app
        queue.handlers[JobKind.PUSH] = scheduling.push
        files = Sources.build(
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
            check_app_installation=app.check_app_installation,
            check_repository=repositories.check_repository,
            connect_github_app=app.connect_github_app,
            disable_auto_sync=scheduling.disable_auto_sync,
            disable_webhook=hooks.disable_webhook,
            enqueue_job=enqueue_job,
            finish_github_app_setup=app.finish_github_app_setup,
            get_auto_sync=scheduling.get_auto_sync,
            get_library_installation_page=repositories.get_library_installation_page,
            list_github_apps=app.list_github_apps,
            list_app_repositories=app.list_app_repositories,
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
            replace_credential=repositories.replace_credential,
            remove_github_app=app.remove_github_app,
            remove_library=contents.remove_library,
            remove_version=contents.remove_version,
            run_job=queue.running.run_job,
            run_next_job=queue.running.run_next_job,
            run_scheduled_checks=scheduling.run_scheduled_checks,
            set_auto_sync=scheduling.set_auto_sync,
            set_webhook=hooks.set_webhook,
            start_github_app_setup=app.start_github_app_setup,
            submit_queued_jobs=queue.running.submit_queued_jobs,
            switch_schedule=scheduling.switch_schedule,
            sync_library=edits.sync_library,
            tag_article=contents.tag_article,
            update_library_settings=edits.update_library_settings,
        )
