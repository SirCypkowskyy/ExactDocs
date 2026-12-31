"""Adding libraries and versions, editing a library's settings, syncing and re-importing."""

from dataclasses import dataclass
from typing import Self

from exactdocs.ingestion.module._absent._fallbacks import Fallbacks
from exactdocs.ingestion.module._absent._stores._no_settings import NoSettings
from exactdocs.ingestion.ports.driven import (
    AccessPolicy,
    GitRemote,
    JobRepository,
    LibraryIds,
    LibraryLocks,
    LibrarySettingsStore,
    NewLibraries,
    RepositoryTree,
    Requester,
)
from exactdocs.ingestion.ports.driving import (
    AddLibrary,
    AddVersion,
    EnqueueJob,
    GetLibraryAccess,
    ReimportVersion,
    UpdateLibrarySettings,
)
from exactdocs.ingestion.use_cases import (
    AddLibraryUseCase,
    AddVersionUseCase,
    GetLibraryAccessUseCase,
    ReimportVersionUseCase,
    SyncLibraryUseCase,
    TagLocks,
    UpdateLibrarySettingsUseCase,
)
from exactdocs_kernel import Clock


@dataclass(frozen=True, slots=True, kw_only=True)
class LibraryEdits:
    """The ports that add to a library, change its settings or bring it up to date."""

    add_library: AddLibrary
    """Creates a library from a git URL and queues its first import."""
    add_version: AddVersion
    """Pins another ref of a library and queues its import."""
    update_library_settings: UpdateLibrarySettings
    """Replaces a library's paths, tag rules and chunking and re-processes its versions."""
    sync_library: SyncLibraryUseCase
    """Re-syncs a library's branch versions; the scheduled checks and pushes call it too."""
    reimport_version: ReimportVersion
    """Re-imports a tag version that moved upstream."""
    get_library_access: GetLibraryAccess
    """Says whether a library has a stored credential."""

    @classmethod
    def build(
        cls,
        *,
        remote: GitRemote,
        fallbacks: Fallbacks,
        jobs: JobRepository,
        clock: Clock,
        enqueue_job: EnqueueJob,
        access: AccessPolicy,
        requester: Requester,
        library_ids: LibraryIds,
        creation_library_ids: LibraryIds | None,
        libraries: NewLibraries,
        tree: RepositoryTree | None,
        settings: LibrarySettingsStore | None,
        settings_locks: LibraryLocks | None,
    ) -> Self:
        """Build the ports; settings edits and added versions share one store and its locks.

        Args:
            remote: Lists a repository's refs.
            fallbacks: The shared adapters: sources and credentials are read here.
            jobs: Where jobs are stored.
            clock: Tells the time.
            enqueue_job: Queues the imports.
            access: Library roles.
            requester: Names the person whose request queues a job.
            library_ids: Tells which library IDs are taken.
            creation_library_ids: Creation-authorized ID probe; defaults to library_ids.
            libraries: Where new libraries go.
            tree: Reads context7.json on add; None: it is not read.
            settings: Where edited settings are stored; None: no library can be edited.
            settings_locks: Order the settings edits of one library; local to this process
                by default.

        Returns:
            The ports.
        """
        store = settings or NoSettings()
        locks = settings_locks or TagLocks()
        sources, vault, github_app = fallbacks.sources, fallbacks.vault, fallbacks.github_app
        return cls(
            add_library=AddLibraryUseCase(
                access=access,
                remote=remote,
                library_ids=creation_library_ids or library_ids,
                libraries=libraries,
                enqueue_job=enqueue_job,
                vault=vault,
                github_app=github_app,
                tree=tree,
            ),
            # Edits and retries take turns under one lock.
            add_version=AddVersionUseCase(
                settings=store,
                locks=locks,
                remote=remote,
                sources=sources,
                jobs=jobs,
                enqueue_job=enqueue_job,
                vault=vault,
                github_app=github_app,
                access=access,
            ),
            update_library_settings=UpdateLibrarySettingsUseCase(
                sources=sources,
                settings=store,
                jobs=jobs,
                enqueue_job=enqueue_job,
                locks=locks,
                access=access,
            ),
            sync_library=SyncLibraryUseCase(
                remote=remote,
                sources=sources,
                jobs=jobs,
                clock=clock,
                enqueue_job=enqueue_job,
                vault=vault,
                access=access,
                requester=requester,
            ),
            reimport_version=ReimportVersionUseCase(
                remote=remote,
                sources=sources,
                jobs=jobs,
                enqueue_job=enqueue_job,
                vault=vault,
                access=access,
            ),
            get_library_access=GetLibraryAccessUseCase(
                vault=vault, sources=sources, library_ids=library_ids, access=access
            ),
        )
