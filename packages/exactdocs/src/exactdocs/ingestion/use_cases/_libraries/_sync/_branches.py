"""Sync a library: queue the import of each branch that moved."""

from collections.abc import Mapping
from dataclasses import dataclass, field

from exactdocs.ingestion.constants import CHECKED_KINDS
from exactdocs.ingestion.dtos import SyncedLibrary, SyncedVersion, SyncLibraryCommand
from exactdocs.ingestion.errors import SyncFailedError, VersionImportingError
from exactdocs.ingestion.kinds import IMPORT_KINDS, JobState
from exactdocs.ingestion.models import (
    Access,
    Credential,
    ImportedRef,
    Job,
    RefKind,
    RemoteRefs,
    SyncErrorCode,
    SyncStatus,
    VersionOrigin,
    ref_tips,
)
from exactdocs.ingestion.ports.driven import (
    AccessPolicy,
    CredentialVault,
    GitRemote,
    JobRepository,
    LibrarySources,
    Requester,
)
from exactdocs.ingestion.ports.driving import EnqueueJob
from exactdocs.ingestion.use_cases._access import require_role
from exactdocs.ingestion.use_cases._busy import busy_refs
from exactdocs.ingestion.use_cases._failures import describe_failure, failure_code, read_failure
from exactdocs.ingestion.use_cases._libraries._sync._cancelled import cancelled_tips
from exactdocs.ingestion.use_cases._libraries._sync._moved import queue_moved
from exactdocs.ingestion.use_cases._libraries._sync._records import SyncRecords
from exactdocs.ingestion.use_cases._libraries._sync._stamp import Stamp
from exactdocs.ingestion.use_cases._nobody import nobody
from exactdocs_kernel import Clock, DomainError


@dataclass(frozen=True, slots=True, kw_only=True)
class SyncLibraryUseCase:
    """Implements ``ports.driving.SyncLibrary``."""

    remote: GitRemote
    """Lists a repository's refs."""
    sources: LibrarySources
    """Where a library's articles come from."""
    jobs: JobRepository
    """Where jobs are stored."""
    clock: Clock
    """Tells the time."""
    enqueue_job: EnqueueJob
    """Queues the imports."""
    vault: CredentialVault
    """Where the library's credential is kept."""
    access: AccessPolicy
    """Decides what the caller may do with the library."""
    requester: Requester = field(default_factory=lambda: nobody)
    """Names the person whose request the sync serves; the jobs it records name them."""

    @property
    def _records(self) -> SyncRecords:
        """Records the jobs a sync adds itself, without queueing them."""
        return SyncRecords(jobs=self.jobs, clock=self.clock)

    async def __call__(
        self,
        command: SyncLibraryCommand,
        *,
        refs: RemoteRefs | None = None,
        scheduled: bool = False,
        origin: VersionOrigin = VersionOrigin.MANUAL,
    ) -> SyncedLibrary:
        """Ask the remote where each branch and tag is now, queue an import for moved branches.

        ``refs`` is what the remote advertised a moment ago (the scheduled check listed it for
        the tags): the remote is not asked again. ``command.refs`` limits the sync to the
        versions of those refs (a push names the branch it moved). A ``scheduled`` sync leaves a
        branch alone (``cancelled``) whose newest sync a person cancelled at the same tip: only
        a new commit, or a sync by hand, queues it again.

        The import is the one of adding a version: pinned to the new commit, it fetches it,
        reuses the chunks of every unchanged blob and activates the new manifest in place of the
        old one (the version keeps its ID). A commit is never checked; a tag is checked but never
        re-imported: one that still names its commit is ``pinned``, one that now names another
        is ``failed`` with ``tag_moved``. A branch whose import is queued or running is reported
        as importing and left alone (the job repository refuses a second one atomically);
        ``VersionImportingError`` is raised only when that left nothing queued.
        If the remote cannot be read (``repo_unreachable``, ``auth_failed``), or a branch or tag
        is gone (``ref_deleted``), the failure is recorded on a failed job of that version (once
        per distinct reason), so users see it next to the version that keeps serving. When a
        version that last failed is fine again, a succeeded job with no work says so. A version
        removed while this runs may still get such a record.

        Args:
            command: The library.
            refs: The refs the remote advertised; ``None`` lists them now.
            scheduled: The scheduled check asks (not a person).
            origin: ``auto`` when the instance syncs on its own (the scheduled check, a push):
                the jobs it queues and records say so, and name no person.

        Returns:
            What happened to each version (``run_started`` says what it raises).
        """
        await require_role(self.access, command.library, Access.CONTRIBUTE)
        stamp = (
            Stamp(origin=VersionOrigin.AUTO, created_by=None)
            if scheduled or origin is VersionOrigin.AUTO
            else Stamp(origin=VersionOrigin.MANUAL, created_by=await self.requester())
        )
        return await self._run(command, refs=refs, scheduled=scheduled, stamp=stamp)

    async def _run(
        self,
        command: SyncLibraryCommand,
        *,
        refs: RemoteRefs | None,
        scheduled: bool,
        stamp: Stamp,
    ) -> SyncedLibrary:
        """Sync the library, as ``__call__`` says, once the caller may.

        Args:
            command: The library to sync.
            refs: The refs the remote advertised; ``None`` lists them now.
            scheduled: The scheduled check asks (not a person).
            stamp: Who the jobs it queues or records are queued by.

        Returns:
            What happened to each version.

        Raises:
            SyncFailedError: The remote could not be read; the failed jobs record it.
            VersionImportingError: A branch's import is running and nothing could be queued.
        """
        library = command.library
        source = await self.sources.get(library)
        versions = await self.sources.imported_versions(library)
        if command.refs is not None:  # a push names the branch it moved: the others are left
            versions = [v for v in versions if v.ref in command.refs]
        checked = [v for v in versions if v.kind in CHECKED_KINDS]
        jobs = await self.jobs.list_for_library(library)  # newest first
        busy = busy_refs(jobs)
        newest: dict[str, Job] = {}
        for job in jobs:
            # As in `list_latest`: an `embed` or `push` job says nothing about how the sync fared.
            if job.version and job.kind in IMPORT_KINDS:
                newest.setdefault(job.version, job)
        tips: dict[tuple[RefKind, str], str] = {}
        if checked:
            credential: Credential | None = None
            try:
                # An unreadable or other-host credential is recorded like any failure to read.
                if refs is None:
                    credential = await self.vault.load(library, source.url.credential_scope)
                    refs = await self.remote.list_refs(source.url, credential=credential)
            except DomainError as raised:
                error = read_failure(raised, credential)
                code = failure_code(error)
                recorded = [
                    (
                        await self._records.failed(
                            library, v, describe_failure(error), code, newest.get(v.ref), stamp
                        )
                    ).id
                    for v in checked
                    if v.ref not in busy
                ]
                raise SyncFailedError(error, recorded, code) from raised
            tips = {(t.kind, t.name): t.commit_sha for t in ref_tips(refs)}
        # The busy check is repeated, atomically, by ``enqueue_job`` (the repository).
        if scheduled:  # a sync a person cancelled is not re-queued at the same tip
            busy = {**cancelled_tips(newest, tips), **busy}
        synced = [await self._sync(library, v, tips, busy, newest, stamp) for v in versions]
        importing = [v for v in synced if v.status is SyncStatus.IMPORTING]
        if importing and not any(v.status is SyncStatus.QUEUED for v in synced):
            raise VersionImportingError(library, importing[0].ref)
        return SyncedLibrary(library_id=library, versions=synced)

    async def _sync(
        self,
        library: str,
        current: ImportedRef,
        tips: Mapping[tuple[RefKind, str], str],
        busy: Mapping[str, Job],
        newest: Mapping[str, Job],
        stamp: Stamp,
    ) -> SyncedVersion:
        """Check one version against the remote's tips.

        Args:
            library: The library ID.
            current: The version.
            tips: The commit of each advertised branch and tag.
            busy: The library's unfinished imports, by ref.
            newest: The newest job of each version, by ref.
            stamp: Who the jobs it queues or records are queued by.

        Returns:
            What happened to the version.
        """

        def outcome(
            status: SyncStatus, commit_sha: str, job_id: str | None = None
        ) -> SyncedVersion:
            """Describe the version's outcome.

            Args:
                status: What happened.
                commit_sha: The commit the version serves or will serve.
                job_id: The job that says so, if any.

            Returns:
                The outcome.
            """
            return SyncedVersion(
                ref=current.ref,
                ref_kind=current.kind,
                status=status,
                previous_commit_sha=current.commit_sha,
                commit_sha=commit_sha,
                job_id=job_id,
            )

        def failure(job: Job) -> SyncedVersion:
            """Describe a version that could not be synced.

            Args:
                job: The failed job that records why.

            Returns:
                The ``failed`` outcome, with the job's error.
            """
            return outcome(SyncStatus.FAILED, current.commit_sha, job.id).model_copy(
                update={"error_code": job.error_code, "error": job.error}
            )

        if current.kind not in CHECKED_KINDS:
            return outcome(SyncStatus.PINNED, current.commit_sha)
        if current.ref in busy:
            held = busy[current.ref]  # importing, or a sync a person cancelled at this tip
            cancelled = held.state is JobState.CANCELLED
            status = SyncStatus.CANCELLED if cancelled else SyncStatus.IMPORTING
            return outcome(status, current.commit_sha, held.id)
        last = newest.get(current.ref)
        tip = tips.get((current.kind, current.ref))
        if tip is None:
            what = "branch" if current.kind is RefKind.BRANCH else "tag"
            reason = f"the {what} {current.ref!r} no longer exists in the repository"
            failed = await self._records.failed(
                library, current, reason, SyncErrorCode.REF_DELETED, last, stamp
            )
            return failure(failed)
        if tip == current.commit_sha:
            noop = await self._records.confirm(library, current, tip, last, stamp)
            kept = SyncStatus.UP_TO_DATE if current.kind is RefKind.BRANCH else SyncStatus.PINNED
            return outcome(kept, tip, noop)
        if current.kind is RefKind.TAG:
            # Never re-imported: a moved tag is a surprise upstream, not an update to follow.
            reason = (
                f"the tag {current.ref!r} now points at commit {tip}, not at {current.commit_sha} "
                "which this version serves; it is not re-imported until you confirm the re-import "
                "of the version at the new commit"
            )
            failed = await self._records.failed(
                library, current, reason, SyncErrorCode.TAG_MOVED, last, stamp
            )
            return failure(failed)
        return await queue_moved(self.enqueue_job, library, current, tip, outcome, stamp)
