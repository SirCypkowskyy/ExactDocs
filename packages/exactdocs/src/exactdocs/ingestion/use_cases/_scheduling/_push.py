"""The push job: sync a branch, or check for new tags, after a push."""

import logging
from dataclasses import dataclass

from exactdocs.ingestion.dtos import SyncLibraryCommand
from exactdocs.ingestion.errors import AutoImportFailedError, SyncFailedError, VersionImportingError
from exactdocs.ingestion.models import Credential, Job, RefKind, VersionOrigin, ref_tips
from exactdocs.ingestion.ports.driven import (
    AutoSyncStore,
    CredentialVault,
    GitRemote,
    JobProgress,
    LibrarySources,
)
from exactdocs.ingestion.ports.driving import SyncLibraryFromRefs
from exactdocs.ingestion.use_cases._failures import read_failure
from exactdocs.ingestion.use_cases._scheduling._auto_imports import AutoImports
from exactdocs.ingestion.use_cases._scheduling._tally import Tally
from exactdocs_kernel import DomainError

log = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, kw_only=True)
class PushJobUseCase:
    """Implements ``ports.driven.JobHandler`` for ``JobKind.PUSH``: what a pushed ref leads to.

    A branch is synced alone (``SyncLibrary`` with ``refs``): the remote is listed with the
    stored credential and an import queued if its tip moved; a deleted branch gets
    ``ref_deleted`` on its version. A tag runs the tag part of the scheduled check (the
    library's ``AutoSync``, ``plan_auto_imports``) without recording a check. The payload's
    commits are never used: the remote is asked.
    """

    sync_library: SyncLibraryFromRefs
    """Syncs the pushed branch."""
    sources: LibrarySources
    """Where the library's repository is read."""
    remote: GitRemote
    """Lists the repository's refs for a pushed tag."""
    vault: CredentialVault
    """Where the library's credential is kept."""
    schedules: AutoSyncStore
    """Where the library's tag pattern is read."""
    auto_imports: AutoImports
    """The tag part of the scheduled check."""

    async def __call__(self, job: Job, progress: JobProgress, /) -> None:
        """Sync the pushed branch, or auto-import after the pushed tag.

        Args:
            job: The ``push`` job: its ``version`` is the ref, its ``ref_kind`` what it is.
            progress: Where the job reports.

        Raises:
            AutoImportFailedError: A tag could not be queued or an old version removed.
        """
        await progress.report(done=0, total=1)
        if job.version is not None and job.ref_kind is RefKind.TAG:
            errors = await self._tag(job.library)
            if errors:
                raise AutoImportFailedError(errors)
        elif job.version is not None:
            await self._branch(job.library, job.version)
        await progress.report(done=1, total=1)

    async def _branch(self, library: str, ref: str) -> None:
        """Sync one branch version; what went wrong is recorded on the version's jobs.

        Args:
            library: The library ID.
            ref: The branch.
        """
        try:
            await self.sync_library(
                SyncLibraryCommand(library=library, refs=(ref,)), origin=VersionOrigin.AUTO
            )
        except VersionImportingError:
            pass  # an import of the branch waits: it runs after this job, at the tip it lists
        except SyncFailedError as failed:  # recorded on a failed job of the version
            log.info("the push sync of %s in %s failed: %s", ref, library, failed)

    async def _tag(self, library: str) -> list[str]:
        """Queue the ``auto`` imports and removals the library's tag pattern asks for now.

        Args:
            library: The library ID.

        Returns:
            What could not be queued or removed.

        Raises:
            DomainError: The remote could not be listed (a login demand without a credential is
                ``not_a_git_repository``).
        """
        auto_sync = await self.schedules.get(library)
        if auto_sync is None or auto_sync.tag_pattern is None:
            return []  # turned off since the push was received
        source = await self.sources.get(library)
        credential: Credential | None = None
        try:
            credential = await self.vault.load(library, source.url.credential_scope)
            refs = await self.remote.list_refs(source.url, credential=credential)
        except DomainError as raised:
            error = read_failure(raised, credential)
            if error is raised:
                raise
            raise error from raised
        return await self.auto_imports.run(auto_sync, ref_tips(refs), Tally())
