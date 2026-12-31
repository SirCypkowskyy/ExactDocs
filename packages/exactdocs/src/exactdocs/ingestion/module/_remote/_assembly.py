"""What ingestion does with a library's repository, put together."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Self

from exactdocs.ingestion.kinds import JobKind
from exactdocs.ingestion.module._absent._fallbacks import Fallbacks
from exactdocs.ingestion.module._inputs import SecretStores
from exactdocs.ingestion.module._remote._github_app import GitHubAppPorts
from exactdocs.ingestion.module._remote._repositories import Repositories
from exactdocs.ingestion.module._remote._scheduling import Scheduling
from exactdocs.ingestion.module._remote._webhooks import Webhooks
from exactdocs.ingestion.ports.driven import (
    AccessPolicy,
    GitRemote,
    JobHandler,
    JobRepository,
    LibraryIds,
    RepositoryTree,
)
from exactdocs.ingestion.ports.driving import EnqueueJob, RemoveVersion, SyncLibraryFromRefs
from exactdocs_kernel import Clock


@dataclass(frozen=True, slots=True, kw_only=True)
class Remote:
    """The ports that look at a repository or sync from it without a person."""

    scheduling: Scheduling
    """The scheduled checks and the ``push`` handler."""
    repositories: Repositories
    """Looking at a repository, and changing the credential it is read with."""
    webhooks: Webhooks
    """The webhook a forge pushes to."""
    github_app: GitHubAppPorts
    """The app private GitHub repositories are read with."""

    @classmethod
    def build(
        cls,
        *,
        fallbacks: Fallbacks,
        stores: SecretStores,
        remote: GitRemote,
        tree: RepositoryTree | None,
        library_ids: LibraryIds,
        jobs: JobRepository,
        clock: Clock,
        enqueue_job: EnqueueJob,
        access: AccessPolicy,
        sync_library: SyncLibraryFromRefs,
        remove_version: RemoveVersion,
        wrap_handler: Callable[[JobKind, JobHandler], JobHandler] | None,
    ) -> Self:
        """Build the four groups of ports.

        Args:
            fallbacks: The shared adapters: sources, credentials, schedules and webhooks.
            stores: Where a connected GitHub App is kept, and what gets to know one.
            remote: Lists a repository's refs.
            tree: Lists files; None disables previews.
            library_ids: Tells which library IDs are taken.
            jobs: Where jobs are stored.
            clock: Tells the time.
            enqueue_job: Queues the imports and syncs.
            access: Library roles.
            sync_library: Re-syncs a library's branch versions.
            remove_version: Removes the versions an auto-import replaces.
            wrap_handler: Wraps the ``push`` handler, given its kind; None: it runs as built.

        Returns:
            The ports.
        """
        return cls(
            scheduling=Scheduling.build(
                fallbacks=fallbacks,
                remote=remote,
                jobs=jobs,
                clock=clock,
                enqueue_job=enqueue_job,
                access=access,
                sync_library=sync_library,
                remove_version=remove_version,
                wrap_handler=wrap_handler,
            ),
            repositories=Repositories.build(
                remote=remote,
                library_ids=library_ids,
                tree=tree,
                fallbacks=fallbacks,
                access=access,
            ),
            webhooks=Webhooks.build(fallbacks=fallbacks, clock=clock, enqueue_job=enqueue_job),
            github_app=GitHubAppPorts.build(fallbacks=fallbacks, stores=stores, clock=clock),
        )
