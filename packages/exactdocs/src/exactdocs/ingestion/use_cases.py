"""Ingestion use cases. Each one satisfies a driving port structurally, without inheriting it."""

import asyncio
import logging
import os
import secrets
import stat
import time
import uuid
import weakref
from collections.abc import Awaitable, Callable, Collection, Generator, Mapping, Sequence
from contextlib import AbstractAsyncContextManager, AsyncExitStack, contextmanager, suppress
from contextvars import ContextVar
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta
from functools import partial
from itertools import starmap
from pathlib import Path
from typing import BinaryIO, Literal, Self

from exactdocs.ingestion.constants import (
    ACTIVE_JOB_STATES,
    CHANGE_JOBS,
    CHECKED_KINDS,
    COLLECT_JOB,
    CONTEXT7_FILE,
    CONTEXT7_MAX_BYTES,
    DEFAULT_GRACE_SECONDS,
    DEFAULT_IMPORT_BATCH_FILES,
    DEFAULT_MAX_ARTICLE_BYTES,
    DEFAULT_MAX_IMAGE_BYTES,
    DEFAULT_MAX_IMAGES_BYTES,
    DEFAULT_MAX_IMPORT_BYTES,
    DEFAULT_STATS_DAYS,
    EMBED_ATTEMPTS,
    EMBED_JOB,
    EMBED_RETRY_SECONDS,
    IMPORT_JOB,
    IMPORT_KINDS,
    INSTRUCTIONS_NOT_READ,
    JOB_SORT_FIELDS,
    KNOWN_BATCH,
    LIBRARY_KINDS,
    MAX_CONTROL_RATIO,
    MAX_IMAGES,
    MAX_INCLUDES,
    MAX_INSTRUCTION_FILE_BYTES,
    MAX_LISTED_REFS,
    MAX_LOGO_BYTES,
    MAX_PREVIEW_FILES,
    MAX_STATS_DAYS,
    MAX_WANTED_IMAGES,
    OUTSIDE_IMAGES_BATCH,
    PARSER_VERSION,
    PERMANENT_IMPORT_FAILURES,
    PUSH_JOB,
    REFRESH_JOB,
    SAVE_EVERY_FILES,
    SAVE_EVERY_SECONDS,
    UNEXPECTED_BACKOFF_CAP,
    UNEXPECTED_ERROR,
    WEBHOOK_DELIVERY_TTL,
    WEBHOOK_SECRET_BYTES,
    JobKind,
)
from exactdocs.ingestion.constants._use_cases import _BOMS, _CASE_CLASH, _MAX_DOUBLINGS, _NOT_TEXT
from exactdocs.ingestion.dtos import (
    AddedLibrary,
    AddedVersion,
    AddLibraryCommand,
    AddVersionCommand,
    AppliedSources,
    ApplySourcesCommand,
    AutoSyncOut,
    CancelJobCommand,
    CheckedRepository,
    CheckRepositoryCommand,
    ChunkingIn,
    Context7Out,
    CredentialIn,
    DisableAutoSyncCommand,
    EnqueueJobCommand,
    GetAutoSyncQuery,
    GetJobQuery,
    GetLibraryAccessQuery,
    JobList,
    JobListQuery,
    JobStats,
    JobStatsQuery,
    JobSummary,
    LatestJob,
    LatestJobs,
    LibrariesInSyncStates,
    LibraryAccess,
    LibraryOutcome,
    ListJobsQuery,
    ListLibraryJobsQuery,
    ListRepositoryRefsQuery,
    PlanSourcesCommand,
    PreviewRepositoryCommand,
    QueuedEmbedding,
    QueueEmbeddingCommand,
    ReceiveWebhookCommand,
    RefOut,
    ReimportedVersion,
    ReimportVersionCommand,
    RemovalResult,
    RemoveLibraryCommand,
    RemoveVersionCommand,
    RepositoryPreview,
    RepositoryRefs,
    RetriedImport,
    RetryWithPathsCommand,
    ScheduledChecks,
    SetAutoSyncCommand,
    SourceLibrary,
    SourcesPlanOut,
    SyncedLibrary,
    SyncedVersion,
    SyncLibraryCommand,
    SyncStatesQuery,
    TagArticleCommand,
    TaggedArticle,
    TagRuleIn,
    UpdatedLibrarySettings,
    UpdateLibrarySettingsCommand,
    WebhookCreated,
    WebhookOut,
    WebhookQuery,
    WebhookReceipt,
)
from exactdocs.ingestion.errors import (
    AutoImportFailedError,
    CheckoutUnreadableError,
    CommitImportedError,
    CredentialsRequiredError,
    EmbeddingUnavailableError,
    FilesOverBudgetError,
    ImportInProgressError,
    ImportNotPinnedError,
    ImportTooLargeError,
    InvalidContext7Error,
    InvalidSourcesError,
    InvalidStatsRangeError,
    InvalidWebhookSignatureError,
    JobCancelledError,
    JobFinishedError,
    JobNotFoundError,
    LibraryAccessDeniedError,
    LibraryCreationDeniedError,
    LibraryIdTakenError,
    NoArticlesError,
    NotAGitRepositoryError,
    NotATagError,
    PreviewBusyError,
    PushQueuedError,
    RefDeletedError,
    RepositoryAuthRequiredError,
    RepositoryTooLargeError,
    RepositoryUnreachableError,
    ReprocessFailedError,
    StoredTextOutdatedError,
    SyncFailedError,
    TagNotMovedError,
    UnknownJobKindError,
    UnknownLibraryError,
    UnknownRefError,
    UnknownVersionError,
    VersionExistsError,
    VersionImportingError,
    WebhookSecretUnreadableError,
)
from exactdocs.ingestion.models import (
    Access,
    ArticleChunk,
    AutoSync,
    ChunkingConfig,
    Context7Config,
    CopiedVersion,
    Credential,
    CurrentLibrary,
    DeclaredLibrary,
    EmbeddedBatch,
    EmbedPlan,
    FetchedFile,
    FileProblem,
    GitRename,
    ImportedArticle,
    ImportedImage,
    ImportedInstruction,
    ImportedRef,
    ImportedVersion,
    ImportSource,
    IncludeRefused,
    InstructionPolicy,
    Job,
    JobFilter,
    JobId,
    JobState,
    LibraryUpdate,
    NewLibrary,
    ParsedArticle,
    PathSelection,
    Person,
    ProblemCode,
    ProposedId,
    PushEvent,
    ReadmeSummary,
    RefKind,
    RemoteRefs,
    Removed,
    RepositoryUrl,
    ResolvedRef,
    SettingsChange,
    SourcesField,
    SourcesPlan,
    StoredArticleTags,
    SyncErrorCode,
    SyncStatus,
    TagRule,
    VersionOrigin,
    Webhook,
    WebhookDelivery,
    WebhookProvider,
    check_credential_fits,
    compose_renames,
    converted_article,
    converted_key,
    git_blob_sha,
    imported_tags,
    instruction_candidates,
    is_restructuredtext,
    is_unordered,
    logo_candidates,
    markdown_include_problems,
    needs_conversion,
    parse_article,
    parse_context7,
    parse_push,
    pick_logo,
    plan_auto_imports,
    plan_sources,
    previous_version,
    readme_summary,
    ref_tips,
    resolve_ref,
    route_push,
    sniff_image,
    verify_webhook,
    webhook_provider,
)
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
    JobProgress,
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
    DisableAutoSync,
    EnqueueJob,
    RemoveLibrary,
    RemoveVersion,
    SetAutoSync,
    SyncLibraryFromRefs,
    UpdateLibrarySettings,
)
from exactdocs_kernel import (
    Clock,
    DomainError,
    NotFoundError,
    Page,
    ValidationError,
    decode_sort_cursor,
    encode_sort_cursor,
    page_offset,
    parse_sort,
)

log = logging.getLogger(__name__)


async def _nobody() -> Person | None:
    """The default ``Requester``: no person asks (the command line, a test).

    Returns:
        ``None``.
    """
    return None


@dataclass(frozen=True, slots=True, kw_only=True)
class _Stamp:
    """Who the jobs of one request are queued by."""

    origin: VersionOrigin
    """``auto`` when the instance asks on its own."""
    created_by: Person | None
    """The person whose request it is; ``None`` for the instance."""


@dataclass(frozen=True, slots=True, kw_only=True)
class _CancelCheck:
    """Tells a running job, between its steps, whether someone cancelled it."""

    jobs: JobRepository
    """Where the job is stored."""
    job_id: JobId
    """The running job."""

    async def __call__(self) -> None:
        """Raise when someone asked to cancel the job.

        Raises:
            JobCancelledError: The job is to stop here, at a step boundary.
        """
        job = await self.jobs.get(self.job_id)
        if job is not None and job.cancel_requested:
            raise JobCancelledError(self.job_id)


async def _stop_if_cancelled() -> None:
    """Raise ``JobCancelledError`` when the job running in this task was cancelled."""
    check = _running_job.get()
    if check is not None:
        await check()


# The cancellation check of the job running in this task (set by ``_run``): the steps of its
# handler call it before each step, however deep they are built. ``None`` outside a job.
_running_job: ContextVar[_CancelCheck | None] = ContextVar("exactdocs_running_job", default=None)


def _credential(sent: CredentialIn | None, repository: RepositoryUrl) -> Credential | None:
    """Convert what a client sent and refuse one the repository's transport cannot carry.

    Args:
        sent: The credential a client sent, if any.
        repository: The repository it is for.

    Returns:
        The credential, or None when none was sent.
    """
    if sent is None:
        return None
    credential = sent.to_model()
    check_credential_fits(repository, credential)
    return credential


"""Branches and tags listed each; a repository with more is cut and flagged ``truncated``."""


async def _require(access: AccessPolicy, library: str, needed: Access) -> None:
    """Refuse unless the caller holds the role ``needed`` on the library.

    Args:
        access: Library roles.
        library: The library ID, any case.
        needed: The role the action needs.

    Raises:
        UnknownLibraryError: The library is hidden from this caller.
        LibraryAccessDeniedError: The caller's role on the library is lower.
    """
    if not await access.allows(library, Access.READ):
        raise UnknownLibraryError(library)
    if needed is not Access.READ and not await access.allows(library, needed):
        raise LibraryAccessDeniedError(library, needed.value)


@dataclass(frozen=True, slots=True, kw_only=True)
class EnqueueJobUseCase:
    """Implements ``ports.driving.EnqueueJob``."""

    jobs: JobRepository
    """Where jobs are stored."""
    clock: Clock
    """Tells the time."""
    handlers: Mapping[JobKind, JobHandler]
    """What runs each job kind; a kind not in it is refused."""
    runner: JobRunner
    """What runs queued jobs."""
    requester: Requester = field(default_factory=lambda: _nobody)
    """Names the person whose request queues the job; an ``auto`` job names nobody."""

    async def __call__(self, command: EnqueueJobCommand) -> JobSummary:
        """Queue the job, recording who asked for it, and hand it to the runner.

        Args:
            command: The job's kind, library and version.

        Returns:
            The queued job.

        Raises:
            UnknownJobKindError: No handler runs jobs of that kind.
        """
        kind = JobKind(command.kind)
        if kind not in self.handlers:
            raise UnknownJobKindError(kind)
        job = Job.queued(
            job_id=_new_job_id(),
            kind=kind,
            library=command.library,
            version=command.version,
            commit_sha=command.commit_sha,
            ref_kind=command.ref_kind,
            origin=command.origin,
            created_by=None if command.origin is VersionOrigin.AUTO else await self.requester(),
            now=self.clock.now(),
        )
        await self.jobs.add(job)
        await self.runner.submit(job)
        return JobSummary.from_model(job)


def _new_job_id() -> JobId:
    """Make a job ID.

    Returns:
        A UUIDv7: time-ordered, so IDs sort like creation time.
    """
    return JobId(str(uuid.uuid7()))


@dataclass(frozen=True, slots=True, kw_only=True)
class GetJobUseCase:
    """Implements ``ports.driving.GetJob``."""

    jobs: JobRepository
    """Where jobs are stored."""
    access: AccessPolicy
    """Decides what the caller may do with the library."""

    async def __call__(self, query: GetJobQuery) -> JobSummary:
        """Fetch one job by its ID.

        Args:
            query: The job's ID.

        Returns:
            The job.

        Raises:
            JobNotFoundError: No job has that ID.
        """
        job = await self.jobs.get(JobId(query.job_id))
        if job is None or not await self.access.allows(job.library, Access.READ):
            raise JobNotFoundError(query.job_id)
        return JobSummary.from_model(
            job, cancellable=job.id in await _cancellable(self.access, [job])
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class CancelJobUseCase:
    """Implements ``ports.driving.CancelJob``."""

    jobs: JobRepository
    """Where jobs are stored."""
    clock: Clock
    """Tells the time."""
    access: AccessPolicy
    """Decides what the caller may do with the library."""

    async def __call__(self, command: CancelJobCommand) -> JobSummary:
        """Cancel a queued job at once, or ask a running one to stop at its next step.

        The request is one atomic write (``JobRepository.cancel``): a job that ends meanwhile
        is reported as it ended. Nothing else is stopped: the embedding an import would have
        queued, say, is a job of its own.

        Args:
            command: The job's ID and who cancels it.

        Returns:
            The job: ``cancelled``, or ``running`` with ``cancelled_at`` while it stops.

        Raises:
            JobNotFoundError: No job has that ID, or its library is hidden from the caller.
            JobFinishedError: The job has ended already (also when it was cancelled before).
        """
        job = await self.jobs.get(JobId(command.job_id))
        if job is None or not await self.access.allows(job.library, Access.READ):
            raise JobNotFoundError(command.job_id)
        await _require(self.access, job.library, Access.CONTRIBUTE)
        now = self.clock.now()
        job.cancelling(command.by, now)  # refuses a job that has ended
        after = await self.jobs.cancel(job.id, by=command.by, now=now)
        if after is None:
            raise JobNotFoundError(command.job_id)
        if after.finished and after.state is not JobState.CANCELLED:  # it ended meanwhile
            raise JobFinishedError(after.id, after.state)
        return JobSummary.from_model(after)


async def _cancellable(access: AccessPolicy, jobs: Sequence[Job]) -> set[str]:
    """Return the IDs of the jobs the caller may cancel now.

    Only unfinished jobs nobody cancelled yet count, and the library roles are asked once per
    library among them.

    Args:
        access: Library roles.
        jobs: The jobs.

    Returns:
        The IDs of those the caller may cancel.
    """
    waiting = [job for job in jobs if not job.finished and not job.cancel_requested]
    allowed = {
        library
        for library in {job.library for job in waiting}
        if await access.allows(library, Access.CONTRIBUTE)
    }
    return {job.id for job in waiting if job.library in allowed}


@dataclass(frozen=True, slots=True, kw_only=True)
class GetLibraryAccessUseCase:
    """Implements ``ports.driving.GetLibraryAccess``."""

    vault: CredentialVault
    """Where credentials are kept."""
    library_ids: LibraryIds
    """Tells which libraries exist."""
    access: AccessPolicy
    """Decides what the caller may do with the library."""

    async def __call__(self, query: GetLibraryAccessQuery) -> LibraryAccess:
        """Report a library with a stored credential as private; ``UnknownLibraryError`` if none.

        Fails closed: a public repository that was given a token anyway counts as private, so its
        images are never linked to the host. Library IDs are lower-case.

        Args:
            query: The library.

        Returns:
            Whether it is private.

        Raises:
            UnknownLibraryError: No library has that ID.
        """
        await _require(self.access, query.library, Access.READ)
        library = query.library.lower()
        if not await self.library_ids.is_taken(ProposedId(library)):
            raise UnknownLibraryError(query.library)
        return LibraryAccess(private=await self.vault.has(library))


async def _job_page(
    jobs: JobRepository,
    access: AccessPolicy,
    query: JobListQuery,
    libraries: frozenset[str] | None,
) -> JobList:
    """Read the page of jobs a query asks for, inside ``libraries``.

    Args:
        jobs: Where jobs are stored.
        access: Decides which of the jobs the caller may cancel.
        query: The filters, the sort, the page size and the cursor.
        libraries: The libraries as spelled in their jobs that the caller may read; ``None`` when
            the caller's reach was not narrowed.

    Returns:
        The page, its next cursor and the count of every match.
    """
    sort = parse_sort(query.sort, allowed=JOB_SORT_FIELDS, default="-id")
    skip = page_offset(cursor=query.cursor, offset=query.offset)
    after = (
        decode_sort_cursor(query.cursor, sort, key_field="id") if query.cursor is not None else None
    )
    job_filter = JobFilter(
        libraries=libraries,
        states=frozenset(query.state or ()),
        kinds=frozenset(query.kind or ()),
        origins=frozenset(query.origin or ()),
        version=query.version,
        text=query.q,
        created_after=query.created_after,
        created_before=query.created_before,
    )
    found = await jobs.search(
        job_filter,
        sort=sort,
        after=after,
        offset=skip,
        limit=query.limit + 1,  # one more than asked tells whether another page follows
    )
    page = list(found[: query.limit])
    more = len(found) > query.limit
    last = page[-1] if more else None
    return JobList.from_page(
        Page(
            items=page,
            next_cursor=(
                None
                if last is None
                else encode_sort_cursor(
                    sort, key_field="id", value=_job_value(last, sort.field), key=last.id
                )
            ),
            total=await jobs.count(job_filter),
        ),
        cancellable=await _cancellable(access, page),
    )


def _job_value(job: Job, field: str) -> str:
    """Return a job's value of a sort field, as the store compares it.

    Args:
        job: The job.
        field: One of ``JOB_SORT_FIELDS``.

    Returns:
        The ID, the creation time as stored (UTC, microseconds), the state, the kind or the library.
    """
    return {
        "id": job.id,
        "created_at": job.created_at.isoformat(timespec="microseconds"),
        "state": job.state.value,
        "kind": job.kind,
        "library": job.library,
    }[field]


@dataclass(frozen=True, slots=True, kw_only=True)
class ListLibraryJobsUseCase:
    """Implements ``ports.driving.ListLibraryJobs``."""

    jobs: JobRepository
    """Where jobs are stored."""
    access: AccessPolicy
    """Decides what the caller may do with the library."""

    async def __call__(self, query: ListLibraryJobsQuery) -> JobList:
        """List a page of the library's jobs, filtered and sorted (newest first by default).

        Args:
            query: The library, the filters, the sort, the page size and the cursor.

        Returns:
            The page, the cursor of the next one when there is one, and the count of every match.
        """
        await _require(self.access, query.library, Access.READ)
        return await _job_page(self.jobs, self.access, query, frozenset({query.library}))


@dataclass(frozen=True, slots=True, kw_only=True)
class ListJobsUseCase:
    """Implements ``ports.driving.ListJobs``."""

    jobs: JobRepository
    """Where jobs are stored."""
    access: AccessPolicy
    """Decides what the caller may do with the library."""

    async def __call__(self, query: ListJobsQuery) -> JobList:
        """List a page of the jobs of the libraries the caller may read.

        Permissions apply first: the jobs of a hidden library are in no page and in no count.

        Args:
            query: The filters, the sort, the page size and the cursor.

        Returns:
            The page, the cursor of the next one when there is one, and the count of every match.
        """
        stored = [
            library
            for library in await self.jobs.libraries()
            if query.library is None or library.casefold() == query.library.casefold()
        ]
        readable = await self.access.readable(stored)
        return await _job_page(
            self.jobs,
            self.access,
            query,
            frozenset(library for library in stored if library.casefold() in readable),
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class ListLatestJobsUseCase:
    """Implements ``ports.driving.ListLatestJobs``."""

    jobs: JobRepository
    """Where jobs are stored."""
    access: AccessPolicy
    """Decides what the caller may do with the library."""

    async def __call__(self) -> LatestJobs:
        """List the newest job of every (library, version), without their skipped files.

        Returns:
            The newest import or refresh of each (library, version).
        """
        # ponytail: not paged; one row per imported version, fine until thousands exist.
        # Only imports are syncs; a collection job has no version and is no state of a library.
        latest = [job for job in await self.jobs.list_latest() if job.kind in IMPORT_KINDS]
        readable = await self.access.readable([job.library for job in latest])
        shown = [job for job in latest if job.library.casefold() in readable]
        cancellable = await _cancellable(self.access, shown)
        return LatestJobs(
            jobs=[LatestJob.from_model(job, cancellable=job.id in cancellable) for job in shown]
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class GetJobStatsUseCase:
    """Implements ``ports.driving.GetJobStats``."""

    jobs: JobRepository
    """Where jobs are stored."""
    clock: Clock
    """Tells today's date, the default last day."""

    async def __call__(self, query: JobStatsQuery) -> JobStats:
        """Count the jobs queued on each UTC day from ``start`` to ``end``, both included.

        One grouped query; the days without jobs are filled in with zeros here.

        Args:
            query: The days; without ``end`` the range ends today, without ``start`` it covers
                ``DEFAULT_STATS_DAYS`` days.

        Returns:
            One entry per day, oldest first.

        Raises:
            InvalidStatsRangeError: The range ends before it starts, or is longer than
                ``MAX_STATS_DAYS`` days.
        """
        end = query.end or self.clock.now().astimezone(UTC).date()
        start = query.start or end - timedelta(days=DEFAULT_STATS_DAYS - 1)
        if start > end:
            message = f"`from` ({start}) is after `to` ({end})"
            raise InvalidStatsRangeError(message)
        if (end - start).days + 1 > MAX_STATS_DAYS:
            message = f"at most {MAX_STATS_DAYS} days at once, from `from` to `to`"
            raise InvalidStatsRangeError(message)
        counts = await self.jobs.daily_counts(
            start=datetime.combine(start, datetime.min.time(), tzinfo=UTC),
            end=datetime.combine(end + timedelta(days=1), datetime.min.time(), tzinfo=UTC),
        )
        return JobStats.of(counts, start=start, end=end)


@dataclass(frozen=True, slots=True, kw_only=True)
class ListLibrariesInSyncStatesUseCase:
    """Implements ``ports.driving.ListLibrariesInSyncStates``."""

    jobs: JobRepository
    """Where jobs are stored."""
    access: AccessPolicy
    """Decides which libraries the caller may read."""

    async def __call__(self, query: SyncStatesQuery) -> LibrariesInSyncStates:
        """Name the libraries whose newest ``import`` or ``refresh`` job is in one of the states.

        One grouped query for every library's latest sync, then one question to the library
        roles for all of them.

        Args:
            query: The states.

        Returns:
            The readable libraries among them, case-folded and sorted.
        """
        wanted = set(query.states)
        matching = [
            library for library, state in (await self.jobs.sync_states()).items() if state in wanted
        ]
        readable = await self.access.readable(matching)
        return LibrariesInSyncStates(
            libraries=sorted({lib.casefold() for lib in matching} & set(readable))
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class RecoverJobsUseCase:
    """Implements ``ports.driving.RecoverJobs``."""

    jobs: JobRepository
    """Where jobs are stored."""
    clock: Clock
    """Tells the time."""
    hooks: Mapping[JobKind, RecoveryHook]
    """What cleans up after an interrupted job, by kind."""
    runner: JobRunner
    """What runs queued jobs."""

    async def __call__(self, *, resuming: Collection[str] = ()) -> None:
        """Run the hook of every job left ``running``, then queue it again to run from scratch.

        A job someone had asked to cancel ends ``cancelled`` after its hook instead. A kind
        without a hook has nothing to clean up. A hook that raises fails its job instead
        of keeping the app from starting, because re-running over unclean state would be worse.
        A job in ``resuming`` is the runner's to resume (from its last durable step) and is
        left alone. Every other queued job is then submitted to the runner, oldest first: also
        the ones queued while it was not running.

        Args:
            resuming: IDs of the jobs the runner resumes on its own.
        """
        # Safe with several processes on one database: a job runs inside its workflow, and the
        # runner lists every executor's live workflows in ``resuming``, so another process's
        # running job is never re-queued here.
        for job in await self.jobs.list_running():
            if job.id in resuming:
                continue
            hook = self.hooks.get(job.kind)
            try:
                if hook is not None:
                    await hook(job)
            except Exception as error:
                log.exception("recovery of job %s (%s) failed", job.id, job.kind)
                await self.jobs.save(
                    job.failed(
                        f"recovery failed: {_describe(error)}",
                        self.clock.now(),
                        code=failure_code(error),
                    )
                )
            else:
                if job.cancel_requested:  # it was stopping when the process ended
                    await self.jobs.save(job.cancelled(self.clock.now()))
                else:
                    await self.jobs.save(job.requeued())
        await _submit_queued(self.jobs, self.runner, resuming)


@dataclass(frozen=True, slots=True, kw_only=True)
class SubmitQueuedJobsUseCase:
    """Implements ``ports.driving.SubmitQueuedJobs``."""

    jobs: JobRepository
    """Where jobs are stored."""
    runner: JobRunner
    """What runs queued jobs."""

    async def __call__(self) -> None:
        """Submit every queued job, oldest first: one the runner did not take when queued runs."""
        await _submit_queued(self.jobs, self.runner, ())


async def _submit_queued(jobs: JobRepository, runner: JobRunner, skip: Collection[str]) -> None:
    """Hand every queued job to the runner, oldest first.

    Args:
        jobs: Where jobs are stored.
        runner: What runs queued jobs.
        skip: IDs of jobs not to hand over.
    """
    for job in await jobs.list_queued():
        if job.id not in skip:
            await runner.submit(job)


@dataclass(frozen=True, slots=True, kw_only=True)
class RunJobUseCase:
    """Implements ``ports.driving.RunJob``."""

    jobs: JobRepository
    """Where jobs are stored."""
    clock: Clock
    """Tells the time."""
    handlers: Mapping[JobKind, JobHandler]
    """What runs each job kind."""
    hooks: Mapping[JobKind, RecoveryHook]
    """What cleans up after an interrupted job, by kind."""

    async def __call__(self, job_id: str, /) -> None:
        """Start (or resume) the job, run its handler and record how it ended.

        A job found ``running`` was interrupted: its kind's recovery hook undoes what the
        interrupted step left half done (a hook that raises fails the job), then the job starts
        over, its handler replaying the durable steps it had completed; one that someone had
        asked to cancel ends ``cancelled`` there instead. A ``cancelled`` job never starts.

        Args:
            job_id: The job's ID.
        """
        job = await self.jobs.get(JobId(job_id))
        if job is None or job.state not in ACTIVE_JOB_STATES:
            return
        if job.state is JobState.RUNNING:
            hook = self.hooks.get(job.kind)
            try:
                if hook is not None:
                    await hook(job)
            except Exception as error:
                log.exception("recovery of job %s (%s) failed", job.id, job.kind)
                failure = f"recovery failed: {_describe(error)}"
                await self.jobs.save(
                    job.failed(failure, self.clock.now(), code=failure_code(error))
                )
                return
            if job.cancel_requested:  # cancelled, then interrupted: it does not start again
                await self.jobs.save(job.cancelled(self.clock.now()))
                return
            job = job.requeued()  # its progress is rebuilt as the steps are replayed
        started = job.started(self.clock.now())
        await self.jobs.save(started)
        await _run(self.jobs, self.clock, self.handlers, started)


@dataclass(frozen=True, slots=True, kw_only=True)
class RunNextJobUseCase:
    """Implements ``ports.driving.RunNextJob``."""

    jobs: JobRepository
    """Where jobs are stored."""
    clock: Clock
    """Tells the time."""
    handlers: Mapping[JobKind, JobHandler]
    """What runs each job kind."""

    async def __call__(self) -> bool:
        """Claim the next job that may run, run it, and record how it ended.

        Returns:
            True when a job ran, whether it succeeded or failed.
        """
        job = await self.jobs.claim_next(self.clock.now())
        if job is None:
            return False
        await _run(self.jobs, self.clock, self.handlers, job)
        return True


async def _run(
    jobs: JobRepository, clock: Clock, handlers: Mapping[JobKind, JobHandler], job: Job
) -> None:
    """Run a started job's handler and store how it ended (raising only if that store fails).

    The handler's steps stop it, between two of them, once someone cancelled the job: it is
    then stored ``cancelled``, with what it had done. A handler that ended before its next step
    boundary ends as it would have (the cancellation came too late).

    Args:
        jobs: Where jobs are stored.
        clock: Tells the time.
        handlers: What runs each job kind.
        job: The started job.
    """
    progress = _Progress(jobs=jobs, job=job)
    handler = handlers.get(job.kind)
    running = _running_job.set(_CancelCheck(jobs=jobs, job_id=job.id))
    try:
        ended = await _attempt(handler, job, progress)
    finally:
        _running_job.reset(running)
    now = clock.now()
    if ended is None:
        final = progress.job.cancelled(now)
    elif ended.failure is None:
        final = progress.job.succeeded(now)
    else:
        final = progress.job.failed(ended.failure, now, code=ended.code)
    try:
        await jobs.save(final)
    except Exception:
        log.exception("could not store the end of job %s (%s)", job.id, job.kind)
        raise


@dataclass(frozen=True, slots=True, kw_only=True)
class _Ended:
    """How a job's handler ended, when it was not cancelled."""

    failure: str | None = None
    """Why it failed, for users; ``None`` when it succeeded."""
    code: str = UNEXPECTED_ERROR
    """The stable code of ``failure``."""


async def _attempt(handler: JobHandler | None, job: Job, progress: JobProgress) -> _Ended | None:
    """Run the handler; return how it ended, or ``None`` when it stopped because it was cancelled.

    Args:
        handler: What runs the job's kind; ``None`` when none is registered.
        job: The started job.
        progress: Where it reports.

    Returns:
        How it ended; ``None`` for a job that stopped at a step boundary, cancelled.
    """
    if handler is None:
        return _Ended(failure=f"no handler is registered for job kind {job.kind!r}")
    try:
        await _stop_if_cancelled()  # cancelled while it was being started
        await handler(job, progress)
    except JobCancelledError:
        log.info("job %s (%s) stopped: it was cancelled", job.id, job.kind)
        return None
    except Exception as error:
        log.exception("job %s (%s) failed", job.id, job.kind)
        return _Ended(failure=_describe(error), code=failure_code(error))
    return _Ended()


@dataclass(slots=True, kw_only=True)  # conventions: allow-mutable-dataclass -- job counters
class _Progress:
    """Implements ``ports.driven.JobProgress``: keeps the latest job, stores it every so often.

    A job over thousands of files would otherwise rewrite its row (and its problem list) for
    each one. The first and the last report are always stored, and ``RunNextJob`` stores the end.
    """

    jobs: JobRepository
    """Where the job is stored."""
    job: Job
    """The job as it is now."""
    saved_done: int = 0
    """``done`` when the job was last stored."""
    reported: bool = False
    """Whether any progress was reported yet."""
    saved_at: float = field(default_factory=time.monotonic)
    """When the job was last stored (``time.monotonic``)."""

    async def chunking(self, *, chunked: int, reused: int) -> None:
        """Record the chunking counts; store the job if it is due.

        Args:
            chunked: Articles cut into chunks.
            reused: Articles whose stored chunks were reused.
        """
        self.job = self.job.chunking(chunked=chunked, reused=reused)
        await self._save_if_due()

    async def parsing(self, *, parsed: int, taken: int) -> None:
        """Record the parsing counts; store the job if it is due.

        Args:
            parsed: Articles parsed.
            taken: Articles taken as stored.
        """
        self.job = self.job.parsing(parsed=parsed, taken=taken)
        await self._save_if_due()

    async def report(self, *, done: int, total: int) -> None:
        """Record the progress; the first, the last and every ``SAVE_EVERY_FILES`` are stored.

        Args:
            done: How much is done.
            total: How much there is.
        """
        self.job = self.job.progressed(done=done, total=total)
        first, self.reported = not self.reported, True
        if first or done == total or done - self.saved_done >= SAVE_EVERY_FILES:
            await self._save()
        else:
            await self._save_if_due()

    async def problem(self, path: str, code: ProblemCode, reason: str) -> None:
        """Record a problem with a file; store the job if it is due.

        Args:
            path: The file's repository path.
            code: What kind of problem it is.
            reason: What happened, in words for users.
        """
        self.job = self.job.with_problem(path, code, reason)
        await self._save_if_due()

    async def _save_if_due(self) -> None:
        """Store the job when ``SAVE_EVERY_SECONDS`` have passed since it was last stored."""
        if time.monotonic() - self.saved_at >= SAVE_EVERY_SECONDS:
            await self._save()

    async def _save(self) -> None:
        """Store the job now."""
        self.saved_done, self.saved_at = self.job.done, time.monotonic()
        await self.jobs.save(self.job)


def _describe(error: Exception) -> str:
    """Return the text users see: a domain error says what is wrong, else only its type.

    Args:
        error: Why the job failed.

    Returns:
        The text.
    """
    return str(error) if isinstance(error, DomainError) else f"unexpected {type(error).__name__}"


def failure_code(error: Exception) -> str:
    """Return the stable code a failed job records for ``error``.

    A repository that cannot be read is ``repo_unreachable``, a refused or unreadable credential
    ``auth_failed`` (callers that sent no credential turn an auth demand into
    ``NotAGitRepositoryError`` first, see ``_anonymous``); any other domain error keeps its own
    code (``no_articles``, ``host_key_changed``...), anything else is ``unexpected``.

    Args:
        error: Why the job failed.

    Returns:
        The code.
    """
    # Upstream failures, by what users can do about them; the git adapter's finer errors stay the
    # HTTP answer of the request that met them (adding a library), a job records the coarse code.
    match error:
        case NotAGitRepositoryError() | RepositoryUnreachableError():
            return SyncErrorCode.REPO_UNREACHABLE
        case RepositoryAuthRequiredError() | CredentialsRequiredError():
            return SyncErrorCode.AUTH_FAILED
    return error.code if isinstance(error, DomainError) else UNEXPECTED_ERROR


def _anonymous(error: DomainError, credential: Credential | None) -> DomainError:
    """Return what ``error`` means for a library read with ``credential``.

    A server that wants a login when none was sent is hiding the repository: it was deleted or
    made private (GitHub answers a missing repository with 401, never 404). Only when a token or
    key was sent and refused is it a credential problem.

    Args:
        error: What reading the repository raised.
        credential: The credential it was read with, if any.

    Returns:
        ``NotAGitRepositoryError`` for a login demand without a credential, else ``error``.
    """
    if credential is None and isinstance(error, RepositoryAuthRequiredError):
        return NotAGitRepositoryError()
    return error


@dataclass(frozen=True, slots=True, kw_only=True)
class CheckRepositoryUseCase:
    """Implements ``ports.driving.CheckRepository``."""

    remote: GitRemote
    """Lists a repository's refs."""
    library_ids: LibraryIds
    """Tells which library IDs are taken."""

    async def __call__(self, command: CheckRepositoryCommand) -> CheckedRepository:
        """Parse the URL, refuse a taken ID, then ask the remote for its default branch.

        Args:
            command: The URL and, optionally, a credential.

        Returns:
            The host, the proposed library ID, the default branch and the SSH host key.

        Raises:
            LibraryIdTakenError: A library already has the ID the URL proposes.
        """
        repository = RepositoryUrl.parse(command.url)
        if await self.library_ids.is_taken(repository.library_id):
            raise LibraryIdTakenError(repository.library_id)
        credential = _credential(command.credential, repository)
        refs = await self.remote.list_refs(repository, "HEAD", credential=credential)
        return CheckedRepository(
            host=repository.host_kind,
            library_id=repository.library_id,
            default_branch=refs.default_branch,
            host_key_fingerprint=await self.remote.host_key_fingerprint(repository),
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class ListRepositoryRefsUseCase:
    """Implements ``ports.driving.ListRepositoryRefs``."""

    remote: GitRemote
    """Lists a repository's refs."""

    async def __call__(self, query: ListRepositoryRefsQuery) -> RepositoryRefs:
        """Parse the URL and list what the remote advertises, at most ``MAX_LISTED_REFS`` each.

        A credential is only used for this one listing: nothing is stored.

        Args:
            query: The URL and, optionally, a credential.

        Returns:
            The default branch, the branches and the tags.
        """
        repository = RepositoryUrl.parse(query.url)
        credential = _credential(query.credential, repository)
        refs = await self.remote.list_refs(repository, credential=credential)
        tips = ref_tips(refs)
        branches = [
            RefOut(name=t.name, commit_sha=t.commit_sha) for t in tips if t.kind is RefKind.BRANCH
        ]
        tags = [RefOut(name=t.name, commit_sha=t.commit_sha) for t in tips if t.kind is RefKind.TAG]
        return RepositoryRefs(
            default_branch=refs.default_branch,
            branches=branches[:MAX_LISTED_REFS],
            tags=tags[:MAX_LISTED_REFS],
            truncated=max(len(branches), len(tags)) > MAX_LISTED_REFS,
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class PreviewRepositoryUseCase:
    """Implements ``ports.driving.PreviewRepository``."""

    remote: GitRemote
    """Lists a repository's refs."""
    tree: RepositoryTree
    """Lists a commit's files and reads its ``context7.json``."""

    async def __call__(self, command: PreviewRepositoryCommand) -> RepositoryPreview:
        """Validate, pin the ref, list the commit's tree and apply the selection to it.

        The same ``PathSelection.selects`` the import uses decides, so the preview and the
        import agree (except for files the import then skips as unreadable or too big). The
        root ``context7.json`` is read too (that one blob, under a preview slot like the
        listing): without paths its selection is the one applied, as adding the library would,
        and the file is returned for the form.

        Args:
            command: The URL, the ref, the paths and, optionally, a credential.

        Returns:
            The matching files, the paths applied and the ``context7.json`` found.
        """
        repository = RepositoryUrl.parse(command.url)
        credential = _credential(command.credential, repository)
        selection = PathSelection.of(command.include_paths, command.exclude_paths)
        refs = await self.remote.list_refs(repository, credential=credential)
        resolved = resolve_ref(refs, command.ref)
        paths = await self.tree.list_files(
            repository,
            resolved.commit_sha,
            refs=_full_refs(resolved.kind, resolved.name),
            credential=credential,
        )
        context7 = await _fetch_context7(self.tree, repository, resolved, credential)
        selection = _prefilled(selection, context7)
        matching = sorted(path for path in paths if selection.selects(path))
        return RepositoryPreview(
            ref=resolved.name,
            ref_kind=resolved.kind,
            commit_sha=resolved.commit_sha,
            files=matching[:MAX_PREVIEW_FILES],
            total=len(matching),
            truncated=len(matching) > MAX_PREVIEW_FILES,
            include_paths=list(selection.include),
            exclude_paths=list(selection.exclude),
            context7=_context7_out(context7),
            context7_warning=context7.warning,
        )


def _prefilled(selection: PathSelection, context7: _Context7Read) -> PathSelection:
    """Keep the paths a user sent; without any, take those of ``context7.json`` (LIB-06).

    Args:
        selection: The paths the user sent.
        context7: What reading ``context7.json`` gave.

    Returns:
        The selection to apply.
    """
    if selection.include or selection.exclude or context7.config is None:
        return selection
    return context7.config.selection or selection


def _context7_out(context7: _Context7Read) -> Context7Out | None:
    """Map a usable ``context7.json`` to the boundary.

    Args:
        context7: What reading it gave.

    Returns:
        The file's settings, or None when there is none or it is ignored.
    """
    return None if context7.config is None else Context7Out.from_model(context7.config)


def _chunking_of(wanted: ChunkingIn | None) -> ChunkingConfig | None:
    """Validate chunking settings sent at the boundary.

    Args:
        wanted: The settings, or None.

    Returns:
        The domain value, or None when none was sent.
    """
    if wanted is None:
        return None
    config = ChunkingConfig(
        split_depth=wanted.split_level,
        min_chars=wanted.min_chars,
        max_chars=wanted.max_chars,
        chunker=wanted.chunker,
    )
    config.refuse_sizes_above_section_bound()
    return config


@dataclass(frozen=True, slots=True, kw_only=True)
class AddLibraryUseCase:
    """Implements ``ports.driving.AddLibrary``."""

    remote: GitRemote
    """Lists a repository's refs."""
    library_ids: LibraryIds
    """Tells which library IDs are taken."""
    access: AccessPolicy
    """Resolves instance-wide library creation permission."""
    libraries: NewLibraries
    """Where new libraries go."""
    enqueue_job: EnqueueJob
    """Queues the import."""
    vault: CredentialVault
    """Where the credential is kept."""
    tree: RepositoryTree | None = None
    """Reads the root ``context7.json``; None: there is none."""

    async def __call__(self, command: AddLibraryCommand) -> AddedLibrary:
        """Check everything that can be checked first, then store the library and queue its import.

        Sent without paths, the library takes those of the root ``context7.json`` at the pinned
        commit (LIB-06), unless ``context7_paths`` is false; paths a user sends win. A chunking
        sent is stored with the library, so its first import already uses it. Without paths,
        ``PreviewBusyError`` (429) when
        the file cannot be read because every preview slot stays busy, before anything is
        stored: changing the paths later re-processes every version, so guessing "every file"
        is no harmless default. The file's title, description and rules are applied by the
        import, which reads it again with the README.
        The credential, if any, is stored (encrypted) before the import is queued, because the
        import reads it. If that or queueing fails, the new library and its credential are
        removed again, so a retry is not met with a 409.

        Args:
            command: The repository, the ref, the paths and the settings of the new library.

        Returns:
            The new library, its pinned ref, its queued import and its ``context7.json``.

        Raises:
            LibraryIdTakenError: A library already has the ID.
            LibraryCreationDeniedError: The caller lacks instance creation permission.
        """
        repository = RepositoryUrl.parse(command.url)
        if not await self.access.can_create(command.library_id or repository.library_id):
            raise LibraryCreationDeniedError
        credential = _credential(command.credential, repository)
        selection = PathSelection.of(command.include_paths, command.exclude_paths)
        tag_rules = TagRule.many([(r.pattern, r.tag) for r in command.tag_rules])
        chunking = _chunking_of(command.chunking)
        library_id = ProposedId(command.library_id or repository.library_id)
        if await self.library_ids.is_taken(library_id):
            raise LibraryIdTakenError(library_id)
        refs = await self.remote.list_refs(repository, credential=credential)
        resolved = resolve_ref(refs, command.ref)
        # Without paths the file decides them for good: a busy slot is a 429, not "every file".
        prefill = command.context7_paths is not False and not (
            selection.include or selection.exclude
        )
        context7 = await _fetch_context7(
            self.tree, repository, resolved, credential, busy_raises=prefill
        )
        if prefill:
            selection = _prefilled(selection, context7)
        created = await self.libraries.add(
            NewLibrary(
                library_id=library_id,
                title=library_id.rsplit("/", 1)[-1],
                source_url=repository.url,
                host=repository.host_kind,
                default_branch=refs.default_branch,
                selection=selection,
                tag_rules=tag_rules,
                chunking=chunking,
            )
        )
        try:
            await _store_credential(
                self.vault, self.access, created, repository.credential_scope, credential
            )
            job = await _enqueue_import(self.enqueue_job, created, resolved)
        except BaseException:
            for undo in (self.vault.delete, self.libraries.discard):
                try:
                    await undo(created)
                except Exception:
                    log.exception(
                        "could not remove library %s after its import failed to queue", created
                    )
            raise
        return AddedLibrary.of(created, resolved, job).model_copy(
            update={
                "include_paths": list(selection.include),
                "exclude_paths": list(selection.exclude),
                "context7": _context7_out(context7),
                "context7_warning": context7.warning,
            }
        )


async def _store_credential(
    vault: CredentialVault,
    access: AccessPolicy,
    library: str,
    scope: str,
    credential: Credential | None,
) -> None:
    """Store a new library's credential, or forget one an earlier library of its ID left.

    Identity hears that the library is private before the credential lands, so no role rule
    for every library reaches it meanwhile.

    Args:
        vault: Where credentials are kept.
        access: Library roles, told whether the library is private.
        library: The library ID.
        scope: Where the credential may be offered.
        credential: The token or deploy key; ``None`` for a public repository.
    """
    if credential is None:
        await vault.delete(library)
        await access.set_private(library, private=False)
        return
    await access.set_private(library, private=True)
    await vault.save(library, scope, credential)


async def _enqueue_import(
    enqueue_job: EnqueueJob,
    library: str,
    resolved: ResolvedRef,
    origin: VersionOrigin = VersionOrigin.MANUAL,
) -> JobSummary:
    """Queue the import of a ref already pinned to its commit.

    Args:
        enqueue_job: Queues the job.
        library: The library ID.
        resolved: The ref and its commit.
        origin: Who asked for the version.

    Returns:
        The queued import.
    """
    return await enqueue_job(
        EnqueueJobCommand(
            kind=IMPORT_JOB,
            library=library,
            version=resolved.name,
            commit_sha=resolved.commit_sha,
            ref_kind=resolved.kind,
            origin=origin,
        )
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class AddVersionUseCase:
    """Implements ``ports.driving.AddVersion``."""

    remote: GitRemote
    """Lists a repository's refs."""
    sources: LibrarySources
    """Where a library's articles come from."""
    jobs: JobRepository
    """Where jobs are stored."""
    enqueue_job: EnqueueJob
    """Queues the import."""
    vault: CredentialVault
    """Where the credential is kept."""
    access: AccessPolicy
    """Decides what the caller may do with the library."""

    settings: UpdateLibrarySettingsUseCase
    """The settings writer shared with ordinary edits."""

    async def retry_with_paths(self, command: RetryWithPathsCommand) -> RetriedImport:
        """Resolve both spellings in one listing before changing paths or queueing.

        An import failure after a successful edit leaves the paths saved for a retry.
        A busy ref keeps its existing job and the settings writer handles reprocessing.

        Args:
            command: The explicit version and replacement paths.

        Returns:
            Stored paths and the pinned import, if newly queued.

        Raises:
            UnknownRefError: Neither spelling names an advertised ref.
        """
        library = command.library
        await _require(self.access, library, Access.ADMINISTER)
        await _require(self.access, library, Access.CONTRIBUTE)
        source = await self.sources.get(library)
        credential = await self.vault.load(library, source.url.credential_scope)
        refs = await self.remote.list_refs(source.url, credential=credential)
        try:
            resolved = resolve_ref(refs, command.ref)
        except UnknownRefError:
            if command.alternate is None:
                raise
            resolved = resolve_ref(refs, command.alternate)
        paths = await self.settings.replace_includes(library, command.include_paths)
        queued = None
        if resolved.name not in _busy_refs(await self.jobs.list_unfinished_for_library(library)):
            try:
                job = await _enqueue_import(self.enqueue_job, library, resolved)
            except VersionImportingError:
                pass  # Another request queued this ref after the busy check.
            else:
                queued = AddedVersion.of(library, resolved, job)
        return RetriedImport(include_paths=paths, ref=resolved.name, queued=queued)

    async def __call__(self, command: AddVersionCommand) -> AddedVersion:
        """Pin the ref like ``AddLibrary`` does and queue the import with the library's settings.

        The import job reads the library's selection and tag rules when it runs, so the version
        is built exactly like the ones before it. Refused (nothing queued): a ref the library
        already has (re-syncing is a different action), a ref whose import is still queued or
        running, and a commit SHA that is already a version under another ref (a tag and a
        branch at one commit stay two versions: the branch moves on).
        The in-progress check is made again, atomically, by the job repository when the job is
        stored, so two simultaneous requests cannot both queue an import of one ref.

        Args:
            command: The library, the ref and, optionally, a new credential.

        Returns:
            The pinned version and its queued import.

        Raises:
            VersionExistsError: The library has a version of that ref.
            CommitImportedError: The commit is already a version under another ref.
            VersionImportingError: An import of the ref is queued or running.
        """
        await _require(self.access, command.library, Access.CONTRIBUTE)
        library = command.library
        source = await self.sources.get(library)
        existing = {v.ref: v for v in await self.sources.imported_versions(library)}
        sent = _credential(command.credential, source.url)
        scope = source.url.credential_scope
        credential = sent or await self.vault.load(library, scope)
        refs = await self.remote.list_refs(source.url, credential=credential)
        resolved = resolve_ref(refs, command.ref)
        if resolved.name in existing:
            raise VersionExistsError(library, resolved.name)
        if resolved.kind is RefKind.COMMIT:
            for ref, version in existing.items():
                if version.commit_sha == resolved.commit_sha:
                    raise CommitImportedError(library, version.commit_sha, ref)
        if resolved.name in _busy_refs(await self.jobs.list_unfinished_for_library(library)):
            raise VersionImportingError(library, resolved.name)
        if sent is not None:
            # Before queueing, because the job reads it; the ref was found with it just now.
            await self.access.set_private(library, private=True)
            await self.vault.save(library, scope, sent)
        job = await _enqueue_import(self.enqueue_job, library, resolved)
        return AddedVersion.of(library, resolved, job)


def _cancelled_tips(
    newest: Mapping[str, Job], tips: Mapping[tuple[RefKind, str], str]
) -> dict[str, Job]:
    """Return the branches whose newest job is a sync a person cancelled at the tip they name now.

    Args:
        newest: The newest job of each version, by ref.
        tips: The commit of each advertised branch and tag.

    Returns:
        Those cancelled jobs, by ref.
    """
    return {
        ref: job
        for ref, job in newest.items()
        if job.state is JobState.CANCELLED
        and job.kind in IMPORT_KINDS
        and job.commit_sha is not None
        and tips.get((RefKind.BRANCH, ref)) == job.commit_sha
    }


def _busy_refs(jobs: Sequence[Job]) -> dict[str, Job]:
    """Return the library's unfinished import jobs by ref.

    Args:
        jobs: The library's jobs; its unfinished ones are enough.

    Returns:
        Each queued or running import, by its version's ref.
    """
    return {
        job.version: job
        for job in jobs
        if job.kind in IMPORT_KINDS and job.state in ACTIVE_JOB_STATES and job.version
    }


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
    requester: Requester = field(default_factory=lambda: _nobody)
    """Names the person whose request the sync serves; the jobs it records name them."""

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
            What happened to each version (``_run`` says what it raises).
        """
        await _require(self.access, command.library, Access.CONTRIBUTE)
        stamp = (
            _Stamp(origin=VersionOrigin.AUTO, created_by=None)
            if scheduled or origin is VersionOrigin.AUTO
            else _Stamp(origin=VersionOrigin.MANUAL, created_by=await self.requester())
        )
        return await self._run(command, refs=refs, scheduled=scheduled, stamp=stamp)

    async def _run(
        self,
        command: SyncLibraryCommand,
        *,
        refs: RemoteRefs | None,
        scheduled: bool,
        stamp: _Stamp,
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
        busy = _busy_refs(jobs)
        newest: dict[str, Job] = {}
        for job in jobs:
            # A `push` job names its ref too, but says nothing about how the version fared.
            if job.version and job.kind != PUSH_JOB:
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
                error = _anonymous(raised, credential)
                code = failure_code(error)
                recorded = [
                    (
                        await self._failed(
                            library, v, _describe(error), code, newest.get(v.ref), stamp
                        )
                    ).id
                    for v in checked
                    if v.ref not in busy
                ]
                raise SyncFailedError(error, recorded, code) from raised
            tips = {(t.kind, t.name): t.commit_sha for t in ref_tips(refs)}
        # The busy check is repeated, atomically, by ``enqueue_job`` (the repository).
        if scheduled:  # a sync a person cancelled is not re-queued at the same tip
            busy = {**_cancelled_tips(newest, tips), **busy}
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
        stamp: _Stamp,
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
            failed = await self._failed(
                library, current, reason, SyncErrorCode.REF_DELETED, last, stamp
            )
            return failure(failed)
        if tip == current.commit_sha:
            noop = await self._confirm(library, current, tip, last, stamp)
            kept = SyncStatus.UP_TO_DATE if current.kind is RefKind.BRANCH else SyncStatus.PINNED
            return outcome(kept, tip, noop)
        if current.kind is RefKind.TAG:
            # Never re-imported: a moved tag is a surprise upstream, not an update to follow.
            reason = (
                f"the tag {current.ref!r} now points at commit {tip}, not at {current.commit_sha} "
                "which this version serves; it is not re-imported until you confirm the re-import "
                "of the version at the new commit"
            )
            failed = await self._failed(
                library, current, reason, SyncErrorCode.TAG_MOVED, last, stamp
            )
            return failure(failed)
        return await self._moved(library, current, tip, outcome, stamp)

    async def _confirm(
        self, library: str, current: ImportedRef, tip: str, last: Job | None, stamp: _Stamp
    ) -> str | None:
        """Record a succeeded no-op job when the version last failed: its error is over.

        Args:
            library: The library ID.
            current: The version.
            tip: The commit its ref names, the one it serves.
            last: The version's newest job, if any.
            stamp: Who the job is queued by.

        Returns:
            The no-op job's ID, or ``None`` when the version did not last fail.
        """
        if last is None or last.state is not JobState.FAILED:
            return None
        now = self.clock.now()
        noop = self._job(library, current, now, stamp, commit_sha=tip).started(now).succeeded(now)
        await self.jobs.add(noop)
        return noop.id

    async def _moved(
        self,
        library: str,
        current: ImportedRef,
        tip: str,
        outcome: Callable[[SyncStatus, str, str | None], SyncedVersion],
        stamp: _Stamp,
    ) -> SyncedVersion:
        """Queue the import of a branch that moved.

        Args:
            library: The library ID.
            current: The version.
            tip: The commit the branch names now.
            outcome: Describes the version's outcome.
            stamp: Who the import is queued by (``enqueue_job`` names the person itself).

        Returns:
            ``queued``; ``importing`` when another request queued it first; ``failed`` when it
            could not be queued.
        """
        try:
            job = await self.enqueue_job(
                EnqueueJobCommand(
                    kind=REFRESH_JOB,  # fails, not resurrects, if the version is removed meanwhile
                    library=library,
                    version=current.ref,
                    commit_sha=tip,
                    ref_kind=RefKind.BRANCH,
                    origin=stamp.origin,
                )
            )
        except VersionImportingError:  # another request queued it since the check above
            return outcome(SyncStatus.IMPORTING, current.commit_sha, None)
        except Exception:
            # The imports queued for other branches stay queued; this one is reported, not lost.
            log.exception("could not queue the sync of %s in %s", current.ref, library)
            return outcome(SyncStatus.FAILED, current.commit_sha, None).model_copy(
                update={"error_code": UNEXPECTED_ERROR, "error": "the import could not be queued"}
            )
        return outcome(SyncStatus.QUEUED, tip, job.id)

    def _job(
        self,
        library: str,
        current: ImportedRef,
        now: datetime,
        stamp: _Stamp,
        *,
        commit_sha: str | None = None,
    ) -> Job:
        """Make a ``refresh`` job of the version, not yet stored.

        Args:
            library: The library ID.
            current: The version.
            now: The time it is queued.
            stamp: Who it is queued by.
            commit_sha: The commit it is pinned to, if any.

        Returns:
            The queued job.
        """
        return Job.queued(
            job_id=JobId(str(uuid.uuid7())),
            kind=REFRESH_JOB,
            library=library,
            version=current.ref,
            commit_sha=commit_sha,
            ref_kind=current.kind,
            now=now,
            origin=stamp.origin,
            created_by=stamp.created_by,
        )

    async def _failed(
        self,
        library: str,
        current: ImportedRef,
        reason: str,
        code: str,
        last: Job | None,
        stamp: _Stamp,
    ) -> Job:
        """Record a failed job, unless the version's newest job already says the same.

        Args:
            library: The library ID.
            current: The version.
            reason: Why it failed, for users.
            code: The stable code.
            last: The version's newest job, if any.
            stamp: Who the job is queued by.

        Returns:
            The failed job, new or the newest one.
        """
        if (
            last is not None
            and last.state is JobState.FAILED
            and (last.error, last.error_code) == (reason, code)
        ):
            return last
        now = self.clock.now()
        job = self._job(library, current, now, stamp).failed(reason, now, code=code)
        await self.jobs.add(job)
        return job


class _NoCheckpoints:
    """The default ``Checkpoints``: every step runs, nothing survives a crash.

    A cancelled job stops before its next step, as with ``StopOnCancel``.
    """

    async def step[T](self, name: str, run: Callable[[], Awaitable[T]], /) -> T:
        """Run the step, unless the job was cancelled; nothing is recorded.

        Args:
            name: The step's name.
            run: Runs the step.

        Returns:
            What ``run`` returned.
        """
        del name
        await _stop_if_cancelled()
        return await run()


@dataclass(frozen=True, slots=True, kw_only=True)
class StopOnCancel:
    """Implements ``ports.driven.Checkpoints``: ``inner``'s steps, the job stopping between them.

    Before each step it reads whether someone cancelled the job running in this task; if so it
    raises ``JobCancelledError`` instead of starting the step. Every step that ran is complete
    (a version activated, a batch of vectors stored), so the job stops with nothing half done,
    and ``RunJob`` records it ``cancelled``. Not for steps run inside another durable step (a
    re-import within a ``reprocess``'s version step): those finish with their step.
    """

    inner: Checkpoints
    """The durable steps (DBOS's), or steps that only run."""

    async def step[T](self, name: str, run: Callable[[], Awaitable[T]], /) -> T:
        """Run the step through ``inner``, unless the job was cancelled.

        Args:
            name: The step's name.
            run: Runs the step.

        Returns:
            What ``run`` returned, now or on the run that completed the step.
        """
        await _stop_if_cancelled()
        return await self.inner.step(name, run)


@dataclass(frozen=True, slots=True, kw_only=True)
class ReimportVersionUseCase:
    """Implements ``ports.driving.ReimportVersion``."""

    remote: GitRemote
    """Lists a repository's refs."""
    sources: LibrarySources
    """Where a library's articles come from."""
    jobs: JobRepository
    """Where jobs are stored."""
    enqueue_job: EnqueueJob
    """Queues the import."""
    vault: CredentialVault
    """Where the library's credential is kept."""
    access: AccessPolicy
    """Decides what the caller may do with the library."""

    async def __call__(self, command: ReimportVersionCommand) -> ReimportedVersion:
        """Ask the remote where the tag is now and queue its import there, as a sync would a branch.

        The import is a ``refresh``: pinned to the new commit, it reuses the chunks of every
        unchanged blob and activates the new manifest in place of the old one, so the version
        keeps its ID and serves the old commit until then; it fails, not resurrects, if the
        version is removed meanwhile. Its job becomes the version's newest, so the ``tag_moved``
        failure a sync recorded is no longer the version's state. The tag is checked again here,
        not taken from that record: only a tag that names another commit now is re-imported.

        Args:
            command: The library and the tag version.

        Returns:
            The commits the version moves between and the queued import.

        Raises:
            UnknownVersionError: The library has no version of that ref.
            NotATagError: The version is a branch or a commit.
            VersionImportingError: An import of it is queued or running.
            _anonymous: The remote could not be read: the error raised, or
                ``NotAGitRepositoryError`` for a login demand without a credential.
            RefDeletedError: The tag is gone upstream.
            TagNotMovedError: The tag still names the commit the version serves.
        """
        await _require(self.access, command.library, Access.CONTRIBUTE)
        library = command.library
        source = await self.sources.get(library)  # an unknown library is not found
        versions = {v.ref: v for v in await self.sources.imported_versions(library)}
        current = versions.get(command.ref)
        if current is None:
            raise UnknownVersionError(library, command.ref)
        if current.kind is not RefKind.TAG:
            raise NotATagError(current.ref, current.kind.value)
        if current.ref in _busy_refs(await self.jobs.list_unfinished_for_library(library)):
            raise VersionImportingError(library, current.ref)
        credential: Credential | None = None
        try:
            credential = await self.vault.load(library, source.url.credential_scope)
            refs = await self.remote.list_refs(source.url, credential=credential)
        except DomainError as raised:
            raise _anonymous(raised, credential) from raised
        tips = {(t.kind, t.name): t.commit_sha for t in ref_tips(refs)}
        tip = tips.get((RefKind.TAG, current.ref))
        if tip is None:
            raise RefDeletedError(current.ref)
        if tip == current.commit_sha:
            raise TagNotMovedError(library, current.ref, tip)
        # The busy check is repeated, atomically, by ``enqueue_job`` (the repository).
        job = await self.enqueue_job(
            EnqueueJobCommand(
                kind=REFRESH_JOB,
                library=library,
                version=current.ref,
                commit_sha=tip,
                ref_kind=RefKind.TAG,
            )
        )
        return ReimportedVersion(
            library_id=library,
            ref=current.ref,
            ref_kind=RefKind.TAG,
            previous_commit_sha=current.commit_sha,
            commit_sha=tip,
            job_id=job.id,
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class TagLocks:
    """One ``asyncio.Lock`` per library: re-tagging (see ``TagArticleUseCase``), settings edits.

    For re-tagging, create one and give the same object to the importer and to tagging; another
    purpose takes another object. Libraries do not wait on each other; a lock nobody holds or
    waits for is dropped.
    """

    _locks: weakref.WeakValueDictionary[str, asyncio.Lock] = field(
        default_factory=weakref.WeakValueDictionary
    )
    """The locks held or waited for, by lower-case library ID."""

    def of(self, library: str) -> asyncio.Lock:
        """Return the lock of ``library`` (`/owner/repo`, any letter case).

        Args:
            library: The library ID.

        Returns:
            The library's lock, shared by every caller of this object.
        """
        key = library.lower()
        lock = self._locks.get(key)
        if lock is None:
            lock = self._locks[key] = asyncio.Lock()
        return lock


def _settings_change(
    current: ImportSource,
    selection: PathSelection,
    tag_rules: Sequence[TagRule],
    chunking: ChunkingConfig,
) -> SettingsChange | None:
    """Say what new settings ask of the versions: re-import, re-chunk, re-tag, or nothing.

    Args:
        current: The stored settings.
        selection: The new paths.
        tag_rules: The new tag rules.
        chunking: The new chunking.

    Returns:
        The widest change, or ``None`` when nothing changed.
    """
    if selection != current.selection:
        return SettingsChange.PATHS
    if chunking != current.chunking:
        return SettingsChange.CHUNKING
    if tuple(tag_rules) != tuple(current.tag_rules):
        return SettingsChange.TAGS
    return None


def _job_changes() -> dict[JobKind, SettingsChange]:
    """The settings change each re-processing job applies.

    Returns:
        ``CHANGE_JOBS`` the other way round.
    """
    return {kind: SettingsChange(change) for change, kind in CHANGE_JOBS.items()}


def _unhealed(jobs: Sequence[Job]) -> SettingsChange | None:
    """Return the widest re-processing that failed and was not redone since (newest first).

    A cancelled one counts as failed: it stopped with some versions not re-processed.

    A failed job is redone by any later job of the same or a greater reach that succeeded, or
    is still queued or running (it reads the settings when it runs): a failed ``reprocess``
    stays unhealed after a ``retag`` or a ``rechunk``, which do not re-import.

    Args:
        jobs: The library's jobs, newest first.

    Returns:
        The change to redo, or ``None``.
    """
    covered = 0
    worst: SettingsChange | None = None
    for job in jobs:
        change = _job_changes().get(job.kind)
        if change is None:
            continue
        if job.state in {JobState.FAILED, JobState.CANCELLED}:
            if change.reach > covered and (worst is None or change.reach > worst.reach):
                worst = change
        else:
            covered = max(covered, change.reach)
    return worst


def _wider(one: SettingsChange, other: SettingsChange | None) -> SettingsChange:
    """Pick the change of greater reach.

    Args:
        one: A change.
        other: Another, if any.

    Returns:
        The one that redoes more; ``one`` on a tie.
    """
    return one if other is None or one.reach >= other.reach else other


@dataclass(frozen=True, slots=True, kw_only=True)
class UpdateLibrarySettingsUseCase:
    """Implements ``ports.driving.UpdateLibrarySettings``."""

    sources: LibrarySources
    """Where a library's settings and versions are read."""
    settings: LibrarySettingsStore
    """Where the settings are stored."""
    jobs: JobRepository
    """Where jobs are stored."""
    enqueue_job: EnqueueJob
    """Queues the re-processing job."""
    locks: LibraryLocks = field(default_factory=TagLocks)
    """Its own per-library locks (not the tag locks): edits of one library take turns."""
    access: AccessPolicy
    """Decides what the caller may do with the library."""

    async def __call__(self, command: UpdateLibrarySettingsCommand) -> UpdatedLibrarySettings:
        """Validate, store, then queue the one job that re-processes every version.

        The job reads the settings and the versions when it runs, and a library's jobs run one
        at a time in queue order: an import queued or running before the edit is re-processed
        after it, one queued after it reads the new settings itself. A queued job that does at
        least what is needed (``reprocess`` > ``rechunk`` > ``retag``) is reused. If the job
        cannot be queued the old settings are put back, so a retry is not "unchanged".
        Settings equal to the stored ones queue the library's last failed re-processing again
        (``_unhealed``), so a retry with the same body re-runs it; else nothing. A smaller edit
        while a wider re-processing is unhealed queues the wider one: a ``retag`` would not
        re-import the version that failed, and would hide the failure.
        Edits of one library take turns (``locks``): read, compare, store, queue and roll back
        are one step against another edit (one process serves the API).

        Args:
            command: The library and its new settings.

        Returns:
            The settings as stored, the change, the job and the versions it re-processes.
        """
        await _require(self.access, command.library, Access.ADMINISTER)
        library = command.library.lower()
        selection = PathSelection.of(command.include_paths, command.exclude_paths)
        tag_rules = TagRule.many([(r.pattern, r.tag) for r in command.tag_rules])
        sent = _chunking_of(command.chunking)
        async with self.locks.of(library):
            change, chunking, refs, job_id = await self._update(library, selection, tag_rules, sent)
        return UpdatedLibrarySettings(
            library_id=library,
            include_paths=list(selection.include),
            exclude_paths=list(selection.exclude),
            tag_rules=[TagRuleIn(pattern=r.pattern, tag=r.tag) for r in tag_rules],
            chunking=ChunkingIn.of(chunking),
            reprocess=change,
            job_id=job_id,
            versions=refs,
        )

    async def replace_includes(self, library: str, paths: Sequence[str]) -> list[str]:
        """Edit only include paths while holding the ordinary settings lock.

        Args:
            library: Library whose explicit ref was pinned by the caller.
            paths: Requested include paths.

        Returns:
            Normalized include paths.

        Raises:
            ValidationError: A version has since been imported.
        """
        await _require(self.access, library, Access.ADMINISTER)
        library = library.lower()
        async with self.locks.of(library):
            if await self.sources.imported_versions(library):
                message = "change the paths of a library with imported versions in the web UI"
                raise ValidationError(message)
            current = await self.sources.get(library)
            selection = PathSelection.of(paths, current.selection.exclude)
            await self._update(library, selection, current.tag_rules, None)
        return list(selection.include)

    async def _update(
        self,
        library: str,
        selection: PathSelection,
        tag_rules: Sequence[TagRule],
        sent: ChunkingConfig | None,
    ) -> tuple[SettingsChange | None, ChunkingConfig, list[str], str | None]:
        """Compare, store and queue; chunking left out (``None``) keeps the stored one.

        Args:
            library: The library ID.
            selection: The new paths.
            tag_rules: The new tag rules.
            sent: The new chunking; ``None`` keeps the stored one.

        Returns:
            The change, the chunking as stored, the versions' refs and the job's ID.
        """
        current = await self.sources.get(library)
        chunking = current.chunking if sent is None else sent
        change = _settings_change(current, selection, tag_rules, chunking)
        if change is None:
            change, refs, job_id = await self._retry(library)
            return change, chunking, refs, job_id
        await self.settings.save(library, selection, tag_rules, chunking)
        # BaseException on purpose: a cancelled request must put the old settings back too.
        try:
            refs = [v.ref for v in await self.sources.imported_versions(library)]
            jobs = await self.jobs.list_for_library(library)
            change = _wider(change, _unhealed(jobs))  # a smaller job would hide that failure
            job_id = await self._queue(library, change) if refs or _busy_refs(jobs) else None
        except BaseException:
            try:
                await self.settings.save(
                    library, current.selection, current.tag_rules, current.chunking
                )
            except Exception:
                log.exception("could not restore the settings of %s", library)
            raise
        return change, chunking, refs, job_id

    async def _retry(self, library: str) -> tuple[SettingsChange | None, list[str], str | None]:
        """Queue the library's widest failed re-processing not redone since; else do nothing.

        Args:
            library: The library ID.

        Returns:
            The change, the versions' refs and the job's ID; ``None``, ``[]``, ``None`` when
            nothing failed.
        """
        change = _unhealed(await self.jobs.list_for_library(library))  # newest first
        if change is None:
            return None, [], None
        refs = [v.ref for v in await self.sources.imported_versions(library)]
        return change, refs, await self._queue(library, change)

    async def _queue(self, library: str, change: SettingsChange) -> str:
        """Queue the job of a change, or reuse a queued one that does at least as much.

        Only the library's unfinished jobs are read: a job to reuse is one still waiting.

        Args:
            library: The library ID.
            change: What the versions need.

        Returns:
            The job's ID.
        """
        reusable = {kind for kind, done in _job_changes().items() if done.reach >= change.reach}
        for job in await self.jobs.list_unfinished_for_library(library):  # newest first
            if job.kind in reusable and job.state is JobState.QUEUED:
                return job.id
        queued = await self.enqueue_job(
            EnqueueJobCommand(kind=CHANGE_JOBS[change], library=library)
        )
        return queued.id


@dataclass(frozen=True, slots=True, kw_only=True)
class _VersionOutcome:
    """What re-processing one version did: the result of its durable step (plain data)."""

    chunked: int = 0
    """Articles cut into chunks."""
    reused: int = 0
    """Articles whose stored chunks were reused."""
    parsed: int = 0
    """Articles parsed."""
    taken: int = 0
    """Articles taken as stored."""
    problems: tuple[FileProblem, ...] = ()
    """The version's file problems, each reason starting with its ref."""
    failure: tuple[str, str] | None = None
    """``(code, reason)`` when the version could not be re-processed and kept what it had."""

    def plus(self, other: Self) -> Self:
        """Return the counters of both added up (problems and failure are left out).

        Args:
            other: Another version's outcome.

        Returns:
            The sums.
        """
        return replace(
            self,
            chunked=self.chunked + other.chunked,
            reused=self.reused + other.reused,
            parsed=self.parsed + other.parsed,
            taken=self.taken + other.taken,
            problems=(),
            failure=None,
        )


@dataclass(slots=True, kw_only=True)  # conventions: allow-mutable-dataclass -- step counters
class _OneVersion:
    """Implements ``ports.driven.JobProgress`` for one version's re-import, inside its step.

    The job counts versions, not files (as ``retag`` does), so a file report is not passed on.
    Chunk and parse counters go on from the versions before, live. Problems are kept for the step's
    result and reported after it, so a resumed job reports them again from the result.
    """

    progress: JobProgress
    """The job's progress."""
    ref: str
    """The version being re-imported."""
    before: _VersionOutcome
    """The counters of the versions before this one."""
    chunked: int = 0
    """Articles of this version cut into chunks."""
    reused: int = 0
    """Articles of this version whose stored chunks were reused."""
    parsed: int = 0
    """Articles of this version parsed."""
    taken: int = 0
    """Articles of this version taken as stored."""
    problems: list[FileProblem] = field(default_factory=list)
    """This version's file problems."""

    async def report(self, *, done: int, total: int) -> None:
        """Ignore a file report: the job counts versions.

        Args:
            done: Files done.
            total: Files in all.
        """
        del done, total

    async def problem(self, path: str, code: ProblemCode, reason: str) -> None:
        """Keep a problem for the step's result, its reason prefixed with the ref.

        Args:
            path: The file's repository path.
            code: What kind of problem it is.
            reason: What happened.
        """
        self.problems.append(FileProblem(path=path, code=code, reason=f"{self.ref}: {reason}"))

    async def chunking(self, *, chunked: int, reused: int) -> None:
        """Keep the counts and pass the job's running totals on.

        Args:
            chunked: Articles of this version cut into chunks.
            reused: Articles of this version whose chunks were reused.
        """
        self.chunked, self.reused = chunked, reused
        await self.progress.chunking(
            chunked=self.before.chunked + chunked, reused=self.before.reused + reused
        )

    async def parsing(self, *, parsed: int, taken: int) -> None:
        """Keep the counts and pass the job's running totals on.

        Args:
            parsed: Articles of this version parsed.
            taken: Articles of this version taken as stored.
        """
        self.parsed, self.taken = parsed, taken
        await self.progress.parsing(
            parsed=self.before.parsed + parsed, taken=self.before.taken + taken
        )

    def outcome(self, failure: tuple[str, str] | None = None) -> _VersionOutcome:
        """Make the step's result.

        Args:
            failure: ``(code, reason)`` when the version failed.

        Returns:
            The version's counters, problems and failure.
        """
        return _VersionOutcome(
            chunked=self.chunked,
            reused=self.reused,
            parsed=self.parsed,
            taken=self.taken,
            problems=tuple(self.problems),
            failure=failure,
        )


async def _versions(sources: LibrarySources, library: str) -> tuple[ImportedRef, ...]:
    """Read a library's versions, as plain data a durable step can store.

    Args:
        sources: Where a library's versions are read.
        library: The library ID.

    Returns:
        The versions.
    """
    return tuple(await sources.imported_versions(library))


@dataclass(frozen=True, slots=True, kw_only=True)
class ReprocessLibraryUseCase:
    """Implements ``ports.driven.JobHandler`` for ``REPROCESS_JOB``.

    Re-imports each version of the library at the commit it serves (``done`` / ``total`` count
    versions), with the library's settings
    as they are now: the refresh importer fetches the commit, reuses the chunks of every blob
    chunked before and activates the new manifest in place of the old one, so each version
    switches at once. A version that fails keeps what it served and the others go on; the job
    then fails with every failure (``ReprocessFailedError``).

    Durable steps (``checkpoints``): the list of versions, then one step per version, in that
    order, so a resumed job takes the same versions in the same order and skips those it had
    finished (or failed). A version's re-import is one step, not the importer's own steps: the
    importer reads the library and its credential before its first step, so a version that
    failed there and succeeds on resume would take steps another version had recorded. A
    version killed halfway starts over (the recovery hook discards its pending manifest).
    ``importer`` must therefore not record steps of its own (give it no checkpoints).
    """

    sources: LibrarySources
    """Where a library's versions are read."""
    importer: JobHandler
    """The refresh importer, without checkpoints of its own."""
    checkpoints: Checkpoints = field(default_factory=_NoCheckpoints)
    """Makes the job's steps durable."""

    async def __call__(self, job: Job, progress: JobProgress, /) -> None:
        """Re-import every version; raising fails the job.

        Args:
            job: The ``reprocess`` job.
            progress: Where the job reports, counting versions.

        Raises:
            ReprocessFailedError: Some versions could not be re-imported.
        """
        step = self.checkpoints.step
        versions = await step("list the versions", partial(_versions, self.sources, job.library))
        await progress.report(done=0, total=len(versions))
        total = _VersionOutcome()
        failures: list[tuple[str, str, str]] = []
        for done, current in enumerate(versions, 1):
            tracker = _OneVersion(progress=progress, ref=current.ref, before=total)
            outcome = await step(
                f"re-import {current.ref}", partial(self._one, job, current, tracker)
            )
            total = total.plus(outcome)
            for problem in outcome.problems:
                await progress.problem(problem.path, problem.code, problem.reason)
            await progress.report(done=done, total=len(versions))
            await progress.chunking(chunked=total.chunked, reused=total.reused)
            await progress.parsing(parsed=total.parsed, taken=total.taken)
            if outcome.failure is not None:
                failures.append((current.ref, *outcome.failure))
        if failures:
            raise ReprocessFailedError(failures)

    async def _one(self, job: Job, current: ImportedRef, tracker: _OneVersion) -> _VersionOutcome:
        """Re-import one version, inside its durable step.

        Args:
            job: The ``reprocess`` job.
            current: The version.
            tracker: The version's progress.

        Returns:
            The version's outcome.
        """
        return await _reimport(self.importer, job, current, tracker)


async def _reimport(
    importer: JobHandler, job: Job, current: ImportedRef, tracker: _OneVersion
) -> _VersionOutcome:
    """Re-import one version at the commit it serves; a failure is the outcome, not raised.

    Args:
        importer: The refresh importer.
        job: The library job.
        current: The version.
        tracker: The version's progress.

    Returns:
        The version's outcome.
    """
    one = replace(
        job,
        kind=REFRESH_JOB,
        version=current.ref,
        commit_sha=current.commit_sha,  # where it is, never where its branch is now
        ref_kind=current.kind,
    )
    try:
        await importer(one, tracker)
    except Exception as error:
        log.warning("re-processing %s %s failed", job.library, current.ref, exc_info=True)
        return tracker.outcome((failure_code(error), _describe(error)))
    return tracker.outcome()


@dataclass(frozen=True, slots=True, kw_only=True)
class RetagLibraryUseCase:
    """Implements ``ports.driven.JobHandler`` for ``RETAG_JOB``: nothing is fetched or chunked.

    Each version's stored articles get the imported tags the library's tag rules give them now
    (with their stored front matter), in one catalog transaction per version, then their chunks
    the same tags: the catalog switches at once, search follows right after. Under the library's
    tag lock, like manual tagging, so the two never interleave. Every article's tags are sent
    to both every time (each side writes only what differs), so a rerun after a crash or a
    failure between the two writes brings the chunks in line. A version that fails keeps what
    it had and the others go on; the job then fails with every failure.

    Durable steps (``checkpoints``): the list of versions, then one per version, so a resumed
    job does not re-tag the versions it had finished. A version killed halfway is re-tagged
    again, which is safe for the reason above.
    """

    sources: LibrarySources
    """Where a library's tag rules and versions are read."""
    tags: ImportedTagStore
    """The imported tags of what each version serves."""
    index: ChunkIndex
    """Where the chunks' tags are refreshed."""
    tag_locks: LibraryLocks
    """The library's tag lock, shared with manual tagging."""
    checkpoints: Checkpoints = field(default_factory=_NoCheckpoints)
    """Makes the job's steps durable."""

    async def __call__(self, job: Job, progress: JobProgress, /) -> None:
        """Re-tag every version; raising fails the job.

        Args:
            job: The ``retag`` job.
            progress: Where the job reports, counting versions.

        Raises:
            ReprocessFailedError: Some versions could not be re-tagged.
        """
        step = self.checkpoints.step
        versions = await step("list the versions", partial(_versions, self.sources, job.library))
        await progress.report(done=0, total=len(versions))
        reused = 0
        failures: list[tuple[str, str, str]] = []
        for done, current in enumerate(versions, 1):
            outcome = await step(
                f"re-tag {current.ref}", partial(self._one, job.library, current.ref)
            )
            reused += outcome.reused
            if outcome.failure is not None:
                failures.append((current.ref, *outcome.failure))
            await progress.chunking(chunked=0, reused=reused)
            await progress.report(done=done, total=len(versions))
        if failures:
            raise ReprocessFailedError(failures)

    async def _one(self, library: str, ref: str) -> _VersionOutcome:
        """Re-tag one version, inside its durable step; a failure is the outcome.

        Args:
            library: The library ID.
            ref: The version's ref.

        Returns:
            The version's outcome.
        """
        try:
            return _VersionOutcome(reused=await self._retag(library, ref))
        except Exception as error:
            log.warning("re-tagging %s %s failed", library, ref, exc_info=True)
            return _VersionOutcome(failure=(failure_code(error), _describe(error)))

    async def _retag(self, library: str, ref: str) -> int:
        """Re-tag one version with the rules as they are now; return its stored articles.

        Args:
            library: The library ID.
            ref: The version's ref.

        Returns:
            How many articles the version has; 0 when it serves nothing.
        """
        rules = (await self.sources.get(library)).tag_rules
        async with self.tag_locks.of(library):
            stored = await self.tags.stored_tags(library, ref)
            if stored is None or not stored.articles:
                return 0
            wanted = {article.path: article.retagged(rules) for article in stored.articles}
            everything = await self.tags.set_imported_tags(stored.manifest_id, wanted)
            if everything:
                await self.index.retag(stored.manifest_id, everything)
            return len(stored.articles)


@dataclass(frozen=True, slots=True, kw_only=True)
class RechunkLibraryUseCase:
    """Implements ``ports.driven.JobHandler`` for ``RECHUNK_JOB``: nothing is fetched.

    Each version's active manifest is copied into a pending one (same articles, images and
    renames), its articles get the imported tags the tag rules give now, and they are cut with
    the library's chunking as it is now, from the stored text: a blob already chunked with that
    config takes its stored chunks. The copy is indexed and activated like an import (manual
    tags last, under the tag lock), so each version switches at once and serves its old chunks
    until then. A version whose text was stored by another parser version is re-imported at its
    commit instead (``importer``, a refresh importer without steps of its own): its text is not
    what the parser gives now, and chunks keyed with the current parser must not be cut from
    it. So is a version with an article whose stored text only a parse of its file can turn
    back into what the parser gave (``CopiedArticle.parsed``, rare). A version that fails keeps
    what it served and the others go on; the job then fails with every failure. ``done`` /
    ``total`` count versions.

    Durable steps (``checkpoints``): the list of versions, then one per version, as for
    ``ReprocessLibraryUseCase``. A version killed halfway starts over (the recovery hook
    discards its pending copy).
    """

    sources: LibrarySources
    """Where a library's settings and versions are read."""
    copier: VersionCopier
    """Copies what a version serves into a pending manifest."""
    chunker: Chunker
    """Cuts articles; configured with the library's chunking."""
    tags: ImportedTagStore
    """The imported tags of the copy."""
    versions: VersionPublisher
    """Activates or discards the copy."""
    index: ChunkIndex
    """Where the copy's chunks are stored."""
    tag_locks: LibraryLocks
    """The library's tag lock, shared with manual tagging."""
    importer: JobHandler
    """The refresh importer, for a version whose stored text is outdated."""
    checkpoints: Checkpoints = field(default_factory=_NoCheckpoints)
    """Makes the job's steps durable."""

    async def __call__(self, job: Job, progress: JobProgress, /) -> None:
        """Re-chunk every version; raising fails the job.

        Args:
            job: The ``rechunk`` job.
            progress: Where the job reports, counting versions.

        Raises:
            ReprocessFailedError: Some versions could not be re-chunked.
        """
        step = self.checkpoints.step
        versions = await step("list the versions", partial(_versions, self.sources, job.library))
        await progress.report(done=0, total=len(versions))
        total = _VersionOutcome()
        failures: list[tuple[str, str, str]] = []
        for done, current in enumerate(versions, 1):
            tracker = _OneVersion(progress=progress, ref=current.ref, before=total)
            outcome = await step(
                f"re-chunk {current.ref}", partial(self._one, job, current, tracker)
            )
            total = total.plus(outcome)
            for problem in outcome.problems:
                await progress.problem(problem.path, problem.code, problem.reason)
            await progress.report(done=done, total=len(versions))
            await progress.chunking(chunked=total.chunked, reused=total.reused)
            await progress.parsing(parsed=total.parsed, taken=total.taken)
            if outcome.failure is not None:
                failures.append((current.ref, *outcome.failure))
        if failures:
            raise ReprocessFailedError(failures)

    async def _one(self, job: Job, current: ImportedRef, tracker: _OneVersion) -> _VersionOutcome:
        """Re-chunk one version from its stored text, inside its durable step.

        A version whose stored text is outdated, or only a parse can rebuild, is re-imported.

        Args:
            job: The ``rechunk`` job.
            current: The version.
            tracker: The version's progress.

        Returns:
            The version's outcome.
        """
        try:
            source = await self.sources.get(job.library)
            chunker = self.chunker.configured(source.chunking)
            copied = await self.copier.copy(
                job.library, current.ref, content_version=PARSER_VERSION
            )
        except StoredTextOutdatedError:
            return await _reimport(self.importer, job, current, tracker)
        except Exception as error:
            log.warning("re-chunking %s %s failed", job.library, current.ref, exc_info=True)
            return tracker.outcome((failure_code(error), _describe(error)))
        if copied is None:  # removed since the versions were listed: nothing to serve
            return tracker.outcome()
        try:
            published = await self._publish(
                job.library, current.ref, copied, source, chunker, tracker
            )
        except Exception as error:
            await _discard_shielded(self.versions, self.index, job.library, copied.manifest_id)
            log.warning("re-chunking %s %s failed", job.library, current.ref, exc_info=True)
            return tracker.outcome((failure_code(error), _describe(error)))
        except BaseException:
            await _discard_shielded(self.versions, self.index, job.library, copied.manifest_id)
            raise
        if not published:
            await _discard_shielded(self.versions, self.index, job.library, copied.manifest_id)
            return await _reimport(self.importer, job, current, tracker)
        return tracker.outcome()

    async def _publish(
        self,
        library: str,
        ref: str,
        copied: CopiedVersion,
        source: ImportSource,
        chunker: Chunker,
        tracker: _OneVersion,
    ) -> bool:
        """Re-tag and re-chunk the copy, index it, then activate it.

        ``False``, with nothing written, when an article to cut is one only its file can
        rebuild (``CopiedArticle.parsed``): the version is then re-imported instead.

        Args:
            library: The library ID.
            ref: The version's ref.
            copied: The pending copy.
            source: The library's settings.
            chunker: Cuts with the library's chunking.
            tracker: The version's progress.

        Returns:
            True once the copy is active.
        """
        blobs = list(dict.fromkeys(a.blob_sha for a in copied.articles))
        found: dict[str, tuple[ArticleChunk, ...]] = {}
        for start in range(0, len(blobs), KNOWN_BATCH):
            found |= await self.index.known(chunker.config_hash, blobs[start : start + KNOWN_BATCH])
        unknown: dict[str, ParsedArticle] = {}
        for article in copied.articles:
            if article.blob_sha not in found and article.blob_sha not in unknown:
                parsed = article.parsed()
                if parsed is None:
                    return False
                unknown[article.blob_sha] = parsed
        wanted = {
            a.path: StoredArticleTags(
                path=a.path, front_matter=a.front_matter, tags=a.tags
            ).retagged(source.tag_rules)
            for a in copied.articles
        }
        tagged = await self.tags.set_imported_tags(copied.manifest_id, wanted)
        cut, failed = await asyncio.to_thread(_cut, chunker, unknown)
        if failed:  # a re-import lists the file and serves the rest
            return False
        every = found | cut
        version = ImportedVersion(
            library=library,
            ref=ref,
            kind=copied.kind,
            commit_sha=copied.commit_sha,
            config_hash=chunker.config_hash,
            articles=tuple(
                ImportedArticle(
                    path=a.path,
                    blob_sha=a.blob_sha,
                    title=a.title,
                    tags=tagged.get(a.path, wanted[a.path].tags),
                    imported=wanted[a.path],
                    front_matter=dict(a.front_matter),
                    content=a.content,
                    chunks=every[a.blob_sha],
                )
                for a in copied.articles
            ),
            refresh=True,
        )
        await tracker.chunking(
            chunked=len(cut), reused=sum(a.blob_sha in found for a in copied.articles)
        )
        await tracker.parsing(parsed=0, taken=len(copied.articles))  # nothing parsed: all stored
        await self.index.index(copied.manifest_id, version)
        await _activate(self.versions, self.index, self.tag_locks, library, copied.manifest_id)
        return True


@dataclass(frozen=True, slots=True, kw_only=True)
class ImportVersionUseCase:
    """Implements ``ports.driven.JobHandler`` for ``IMPORT_JOB``: a whole version or nothing.

    Fetch the pinned commit, read every selected file, parse those no earlier import stored (the
    same path, blob and ``PARSER_VERSION``: the others are taken from ``stored``, their tags
    derived again), chunk the blobs no earlier import chunked, store everything as a pending
    manifest, index its chunks, then activate it.
    Readers see the previous state until the last step; any failure (also a cancellation)
    discards what was stored, so a version never shows half of its articles.

    Images the articles reference (``![](img/a.png)``) are imported too: the ones the first
    checkout already holds are read from it, the others (outside the selected paths) are fetched
    in a second, literal-path checkout bounded by ``max_images_bytes``. Each is sniffed (PNG,
    JPEG, GIF, WebP, SVG), at most ``max_image_bytes`` big, and the version keeps at most
    ``MAX_IMAGES`` / ``max_images_bytes`` of them; any other image is listed as a problem and the
    import goes on.

    Images are held as bytes until stored, then again in the bridge's DTOs, the SQL parameters and
    the sorted manifest: budget about 8 x ``max_images_bytes`` per job at the peak, twice with
    two jobs at once (the 32 MiB default is a few hundred MiB).

    Memory: the selected text of the version is held in memory until it is stored, and again as
    chunks, as DTOs in the bridges and as SQL parameters, so a job needs several times
    ``max_import_bytes`` at its peak (and the worker runs two jobs at once). The budget makes the
    import fail with a clear error instead of the process being killed. Batched storing (the
    catalog would need an "append to a pending manifest" step) would lift the limit.
    """

    gateway: GitGateway
    """Fetches the pinned commit's files."""
    chunker: Chunker
    """Cuts articles; configured with the library's chunking."""
    sources: LibrarySources
    """Where the library's repository, settings and versions are read."""
    versions: VersionPublisher
    """Stores, activates or discards the version's manifest."""
    index: ChunkIndex
    """Where the version's chunks are stored."""
    vault: CredentialVault
    """Where the library's credential is kept."""
    max_article_bytes: int = DEFAULT_MAX_ARTICLE_BYTES
    """The most bytes one article may have; a bigger one is skipped."""
    max_import_bytes: int = DEFAULT_MAX_IMPORT_BYTES
    """The most bytes of text the version's articles may add up to."""
    max_image_bytes: int = DEFAULT_MAX_IMAGE_BYTES
    """The most bytes one image may have."""
    max_images_bytes: int = DEFAULT_MAX_IMAGES_BYTES
    """The most bytes the version's images may add up to."""
    refresh: bool = False
    """Re-import a version the catalog has: fail, not re-create it, if it was removed."""
    renames: RenameSource | None = None
    """Where renames come from; without it none are detected. Never a reason to fail."""
    stored: StoredArticleSource | None = None
    """What earlier imports stored; without it every file is parsed."""
    checkpoints: Checkpoints = field(default_factory=_NoCheckpoints)
    """Makes the steps durable: a resumed import skips the files it had parsed and chunked."""
    batch_files: int = DEFAULT_IMPORT_BATCH_FILES
    """Files parsed and chunked per durable step."""
    tag_locks: LibraryLocks = field(default_factory=TagLocks)
    """Shared with ``TagArticleUseCase``: see there."""
    guidance: GuidancePolicy | None = None
    """Says whether the library keeps its instruction files (RET-08); without it none are kept."""
    files: RepositoryFiles | None = None
    """Reads the instruction files (RET-08); without it none are kept."""
    converters: Sequence[MarkupConverter] = ()
    """Write articles in other markups as Markdown: reStructuredText (#435), AsciiDoc (#752); an
    article no converter takes is skipped."""
    logos: LibraryLogos | None = None
    """Keeps the default version's logo (#504); without it (or ``files``) none is looked for."""

    async def __call__(self, job: Job, progress: JobProgress, /) -> None:
        """Run the import, skipping the steps a run before a crash completed; raising fails it.

        The steps, in order: list the selected files; parse and chunk them ``batch_files`` at a
        time; read the README and the images; fetch the images outside the selection; detect
        renames; publish. Each one's result is a checkpoint, so a resumed import starts at the
        first step it had not finished. The commit is fetched only when a step needs its files
        (a resume that only has publishing left fetches nothing). Every step is safe to run
        again: it reads the pinned commit, and what it stores is keyed by content.

        Args:
            job: The import job, pinned to a version and a commit.
            progress: Where the job reports, counting files.

        Raises:
            ImportNotPinnedError: The job names no version or no commit.
            _anonymous: The repository wanted a login: ``NotAGitRepositoryError`` when no credential
                was sent, else ``RepositoryAuthRequiredError``.
            NoArticlesError: No file of the commit matches the library's paths.
        """
        if job.version is None or job.commit_sha is None:
            raise ImportNotPinnedError
        source = await self.sources.get(job.library)
        # Unreadable or for another host: CredentialsRequiredError fails the job.
        credential = await self.vault.load(job.library, source.url.credential_scope)
        # A job queued without a kind is imported as a bare commit: the SHA is what is fetched.
        refs = _full_refs(job.ref_kind or RefKind.COMMIT, job.version)
        step = self.checkpoints.step
        # A step of its own: a resumed import cuts and labels its chunks with the config its
        # first run read, even if the library's chunking was edited in between.
        chunker = self.chunker.configured(
            await step("read the chunking settings", partial(_same, source.chunking))
        )
        try:
            async with AsyncExitStack() as stack:
                checkout = _Checkout(
                    fetch=lambda: self.gateway.fetch(
                        source.url,
                        str(job.commit_sha),
                        source.selection,
                        refs=refs,
                        credential=credential,
                    ),
                    stack=stack,
                )
                paths = await step(
                    "list the selected files", lambda: _list(self.gateway, checkout, source)
                )
                articles, wanted = await self._articles(
                    checkout, job.library, job.version, paths, source, chunker, progress
                )
                readme, context7, taken = await step(
                    "read the README, context7.json and the images",
                    lambda: self._assets(checkout, wanted),
                )
        except RepositoryAuthRequiredError as error:
            raise _anonymous(error, credential) from error
        if not articles:
            raise NoArticlesError
        for note in context7.notes():
            await progress.problem(CONTEXT7_FILE, ProblemCode.CONTEXT7, note)
        # After the fetch above has given its slot back: a second slot held while waiting for one
        # could deadlock two imports.
        images = await self._images(job, source, credential, taken, progress)
        renamed_from, renames = await step(
            "detect renames", lambda: self._renames(job, source, credential, refs, articles)
        )
        await step(
            "publish",
            partial(
                self._publish,
                ImportedVersion(
                    library=job.library,
                    ref=job.version,
                    kind=job.ref_kind or RefKind.COMMIT,
                    commit_sha=job.commit_sha,
                    config_hash=chunker.config_hash,
                    articles=tuple(articles),
                    images=images,
                    refresh=self.refresh,
                    renamed_from=renamed_from,
                    renames=renames,
                    origin=job.origin,
                    # After "detect renames": a step of its own, run before "publish".
                    instructions=await self._instructions(job, source, credential, paths, progress),
                ),
            ),
        )
        # Not a step: it never fails the import, reads what is imported now and replaces whole
        # maps, so running it again after a crash is the right thing to do.
        await self._renew_newer(job, job.ref_kind or RefKind.COMMIT, source, credential, refs)
        await self._describe(job.library, job.version, readme, context7)
        await self._logo(job, source, credential, readme)

    async def _describe(
        self, library: str, ref: str, readme: ReadmeSummary, context7: _Context7Read
    ) -> None:
        """Offer the version's text and rules; ``context7.json`` wins over the README (LIB-07).

        The version is live now: a catalog that cannot take them must not fail it. The catalog
        keeps a user's edits over both.

        Args:
            library: The library ID.
            ref: The version's ref.
            readme: What the root README says.
            context7: What reading ``context7.json`` gave.
        """
        config = context7.config or Context7Config()
        try:
            await self.versions.describe(
                library=library,
                ref=ref,
                title=config.project_title or readme.title,
                description=config.description or readme.description,
                rules=config.rules,
            )
        except Exception:
            log.exception("could not apply the README of %s %s", library, ref)

    async def _logo(
        self,
        job: Job,
        source: ImportSource,
        credential: Credential | None,
        readme: ReadmeSummary,
    ) -> None:
        """Find the default version's logo and offer it to the catalog (#504); never raises.

        Only an import of the version that is the library's default now looks: the README's
        logo images, then the conventional files (``logo_candidates``), are read from the pinned
        commit (``RepositoryFiles``, also outside the selected paths, at most ``MAX_LOGO_BYTES``
        each), and the first one ``check_logo`` keeps is offered; none is offered as ``None``,
        which removes the library's logo. The version is live already: whatever goes wrong
        (the remote, the catalog) is logged and the library keeps the logo it had. Not a step:
        it reads what is imported now and replaces the logo as a whole, so a resumed import
        simply does it again.

        Args:
            job: The import, pinned to a version and a commit.
            source: The library's repository.
            credential: Its credential, if any.
            readme: What the root README says, with its logo images.
        """
        if self.logos is None or self.files is None or not job.version or not job.commit_sha:
            return
        try:
            if not await self.logos.wants_logo(job.library, job.version):
                return
            candidates = logo_candidates(readme.logos, source.url)
            found = await self.files.read_files(
                source.url,
                job.commit_sha,
                candidates,
                max_bytes=MAX_LOGO_BYTES,
                refs=_full_refs(job.ref_kind or RefKind.COMMIT, job.version),
                credential=credential,
            )
            logo = await asyncio.to_thread(pick_logo, candidates, found)
            await self.logos.offer_logo(library=job.library, ref=job.version, logo=logo)
        except DomainError as error:  # expected: unreachable, auth, the library removed, ...
            log.warning("no logo for %s %s: %s", job.library, job.version, type(error).__name__)
        except Exception:  # a logo is never a reason to fail an import
            log.exception("no logo for %s %s", job.library, job.version)

    async def _publish(self, version: ImportedVersion) -> None:
        """Store the version as a pending manifest, index its chunks, then activate it.

        Any failure after the store discards what this run stored. What a run killed halfway
        left pending is discarded by the recovery hook before the job resumes.

        Args:
            version: The imported version.
        """
        manifest_id: str | None = None
        try:
            manifest_id = await self.versions.store(version)
            await self.index.index(manifest_id, version)
            await _activate(self.versions, self.index, self.tag_locks, version.library, manifest_id)
        except BaseException:
            await _discard_shielded(self.versions, self.index, version.library, manifest_id)
            raise

    async def _assets(
        self, checkout: _Checkout, wanted: Sequence[str]
    ) -> tuple[ReadmeSummary, _Context7Read, _ImageBudget]:
        """Read the root README and ``context7.json``, and the wanted images the checkout holds.

        Args:
            checkout: The commit's checkout.
            wanted: The image paths the articles reference.

        Returns:
            The README's summary, ``context7.json``, and the images read with the budget.
        """
        folder = await checkout.folder()
        readme, context7 = await asyncio.to_thread(_root_files, folder, self.max_article_bytes)
        taken = _ImageBudget(per_image=self.max_image_bytes, total=self.max_images_bytes)
        taken.absent = await asyncio.to_thread(_read_images, folder, wanted, taken)
        return readme, context7, taken

    async def _renames(
        self,
        job: Job,
        source: ImportSource,
        credential: Credential | None,
        refs: Sequence[str],
        articles: Sequence[ImportedArticle],
    ) -> tuple[str | None, tuple[GitRename, ...]]:
        """Find the renames to store with the version: ``(None, ())`` whatever goes wrong.

        A numeric tag gets what changed since the previous tag, also when a moved tag is
        re-imported; any other tag gets none. A branch (or commit) builds its map up: the
        renames its earlier syncs found are chained with this sync's (``compose_renames``). Old
        paths are filtered by the library's *current* selection, which may differ from the one
        the previous version was imported with.

        Args:
            job: The import job.
            source: The library's settings.
            credential: The library's credential, if any.
            refs: Full ref names to try when a bare SHA is refused.
            articles: The version's articles.

        Returns:
            The ref the renames start from (also when nothing moved) and the renames, or
            ``(None, ())`` when no version was compared.
        """
        if self.renames is None or job.version is None or job.commit_sha is None:
            return None, ()
        imported = await self._quietly(job, self.sources.imported_versions(job.library), [])
        before = previous_version(job.version, imported)
        if before is None or (before.ref == job.version and before.kind is RefKind.TAG):
            # A tag has no map of its own past: a re-imported (moved) tag without a numeric
            # order has nothing to be compared with, as when it was first imported.
            return None, ()
        unordered = is_unordered(job.version)
        earlier = (
            await self._quietly(job, self.sources.renames_of(job.library, job.version), [])
            if unordered
            else []
        )
        found = (
            []
            if before.commit_sha == job.commit_sha
            else await self._quietly(
                job,
                self.renames.renames(
                    source.url,
                    before.commit_sha,
                    job.commit_sha,
                    refs=[*refs, *_full_refs(before.kind, before.ref)],
                    credential=credential,
                ),
                None,
            )
        )
        paths = {article.path for article in articles}
        kept = [
            rename
            for rename in found or ()
            if rename.new_path in paths
            and rename.old_path != rename.new_path
            and rename.old_path.isprintable()  # not a stray byte (a surrogate) or a control
            and source.selection.selects(rename.old_path)
        ]
        result = compose_renames(earlier, kept, paths) if unordered else tuple(kept)
        if found is None and not result:
            return None, ()  # git could not compare the two commits: no link is known
        # Also when nothing moved: the link tells the catalog which version this one follows,
        # so a path can be followed across several versions (#201).
        return before.ref, result

    async def _renew_newer(
        self,
        job: Job,
        kind: RefKind,
        source: ImportSource,
        credential: Credential | None,
        refs: Sequence[str],
    ) -> None:
        """Detect the renames of each newer version whose previous version this one now is.

        A version's map is found when it is imported, against the closest older version
        imported by then; an older one imported later is closer, so the newer map is found
        again against it (git rename detection only, no re-chunking), and manual tags follow
        the new map, chunks included. The version is live already: nothing here fails it, and
        a map git cannot give leaves the newer one as it was.

        Args:
            job: The import job.
            kind: What the job's ref is.
            source: The library's settings.
            credential: The library's credential, if any.
            refs: Full ref names to try when a bare SHA is refused.
        """
        if self.renames is None or job.version is None or job.commit_sha is None:
            return
        listed = await self._quietly(job, self.sources.imported_versions(job.library), [])
        this = ImportedRef(ref=job.version, kind=kind, commit_sha=job.commit_sha)
        imported = [*(v for v in listed if v.ref != job.version), this]
        newer = [
            v
            for v in imported
            if v.ref != job.version and previous_version(v.ref, imported) == this
        ]
        for version in newer:
            found = await self._quietly(
                job,
                self.renames.renames(
                    source.url,
                    job.commit_sha,
                    version.commit_sha,
                    refs=[*_full_refs(version.kind, version.ref), *refs],
                    credential=credential,
                ),
                None,
            )
            if found is None:
                continue
            kept = [
                rename
                for rename in found
                if rename.old_path != rename.new_path
                and rename.old_path.isprintable()
                and source.selection.selects(rename.old_path)
            ]
            try:
                await self._replace_renames(job.library, version.ref, job.version, kept)
            except Exception:  # the newer version keeps its map; this import is done
                log.exception("could not renew the renames of %s %s", job.library, version.ref)

    async def _replace_renames(
        self, library: str, ref: str, from_ref: str, renames: Sequence[GitRename]
    ) -> None:
        """Store the map with the version ``ref`` serves; copy the tags it moves to the chunks.

        Args:
            library: The library ID.
            ref: The version whose map is replaced.
            from_ref: The version the renames start from.
            renames: The renames.
        """
        async with self.tag_locks.of(library):
            retagged = await self.versions.replace_renames(
                library, ref, from_ref=from_ref, renames=renames
            )
            for manifest_id, articles in retagged.items():
                if articles:
                    await self.index.retag(manifest_id, articles)

    @staticmethod
    async def _quietly[T](job: Job, call: Awaitable[T], fallback: T) -> T:
        """Await ``call``; a failure (never a cancellation) is logged and ``fallback`` returned.

        Args:
            job: The import job, for the log.
            call: What to await.
            fallback: What to return when it fails.

        Returns:
            What ``call`` gave, or ``fallback``.
        """
        try:
            return await call
        except DomainError as error:  # expected: unreachable, auth, too large, ...
            log.warning("no renames known for %s %s: %s", job.library, job.version, type(error))
        except Exception:  # a missing rename map must never fail an import
            log.exception("no renames known for %s %s", job.library, job.version)
        return fallback

    async def _images(
        self,
        job: Job,
        source: ImportSource,
        credential: Credential | None,
        taken: _ImageBudget,
        progress: JobProgress,
    ) -> tuple[ImportedImage, ...]:
        """Add the images outside the selection (a step) to ``taken``'s; list the ones left out.

        Args:
            job: The import job.
            source: The library's settings.
            credential: The library's credential, if any.
            taken: The images the checkout held, with their budget.
            progress: Where the images left out are listed.

        Returns:
            Every image the version keeps.
        """
        outside = await self.checkpoints.step(
            "fetch the images outside the selection",
            lambda: self._outside_images(job, source, credential, taken),
        )
        for skip in (*taken.skipped, *outside.skipped, *(_Missing(path=p) for p in outside.absent)):
            await progress.problem(
                skip.path.encode(errors="replace").decode(), skip.code, skip.reason
            )
        return (*taken.images, *outside.images)

    async def _instructions(
        self,
        job: Job,
        source: ImportSource,
        credential: Credential | None,
        paths: Sequence[str],
        progress: JobProgress,
    ) -> tuple[ImportedInstruction, ...]:
        """Keep the commit's instruction files when the library's repo guidance is on (a step).

        The root's and every selected file's folder's ``AGENTS.md`` / ``CLAUDE.md``, also
        outside the selected paths, each read on its own (``RepositoryFiles``): one too big, not
        text or not a regular file is listed as a problem and the others are kept, and a read
        that fails altogether is listed too (``instruction_files``). Reading the setting is part
        of the step, so a resumed import keeps what its first run decided.

        Args:
            job: The import.
            source: The library's repository and selection.
            credential: Its credential, if any.
            paths: The selected files.
            progress: Where problems are listed.

        Returns:
            The files kept; none with repo guidance off.
        """
        found = await self.checkpoints.step(
            "fetch the instruction files",
            lambda: self._fetch_instructions(job, source, credential, paths),
        )
        for skip in found.skipped:
            await progress.problem(skip.path, skip.code, skip.reason)
        if found.failure is not None:
            await progress.problem("", ProblemCode.INSTRUCTION_FILES, found.failure)
        return found.files

    async def _fetch_instructions(
        self,
        job: Job,
        source: ImportSource,
        credential: Credential | None,
        paths: Sequence[str],
    ) -> _Instructions:
        """Fetch and read the instruction files, if the library keeps them; never raises.

        They are a nicety for agentic retrieval: a fetch that fails is logged (by class) and
        the version is imported without them, never failed.

        Args:
            job: The import.
            source: The library's repository and selection.
            credential: Its credential, if any.
            paths: The selected files.

        Returns:
            The files read and the ones turned away.
        """
        if (
            self.guidance is None
            or self.files is None
            or job.commit_sha is None
            or job.version is None
        ):
            return _Instructions()
        if await self.guidance.instruction_policy(job.library) is not InstructionPolicy.KEEP:
            return _Instructions()
        wanted = instruction_candidates(paths)
        try:
            found = await self.files.read_files(
                source.url,
                job.commit_sha,
                wanted,
                max_bytes=MAX_INSTRUCTION_FILE_BYTES,
                refs=_full_refs(job.ref_kind or RefKind.COMMIT, job.version),
                credential=credential,
            )
        except DomainError as error:  # expected: unreachable, auth, ...
            log.warning("no instruction files for %s: %s", job.library, type(error).__name__)
            return _Instructions(failure=f"{INSTRUCTIONS_NOT_READ} ({type(error).__name__})")
        except Exception:  # never a reason to fail an import
            log.exception("no instruction files for %s", job.library)
            return _Instructions(failure=INSTRUCTIONS_NOT_READ)
        return _instructions_of(wanted, found)

    async def _outside_images(
        self,
        job: Job,
        source: ImportSource,
        credential: Credential | None,
        taken: _ImageBudget,
    ) -> _ImageBudget:
        """Fetch the images the first checkout lacked (outside the selection).

        Returns only what this step adds (its images, skips and the paths the commit lacks), on
        what is left of ``taken``'s budget: the images of the checkout are stored once, by the
        step that read them.

        Args:
            job: The import job.
            source: The library's settings.
            credential: The library's credential, if any.
            taken: The images the checkout held, with their budget.

        Returns:
            What this step adds, on what is left of ``taken``'s budget.
        """
        outside = _ImageBudget(
            per_image=taken.per_image, total=taken.total, count=taken.count, used=taken.used
        )
        if not (taken.absent and job.commit_sha and job.version):
            outside.absent = list(taken.absent)
            return outside
        refs = _full_refs(job.ref_kind or RefKind.COMMIT, job.version)
        size = OUTSIDE_IMAGES_BATCH
        pending = [taken.absent[i : i + size] for i in range(0, len(taken.absent), size)]
        fits = False  # a fetch of no file passed the fetch limits
        while pending:
            batch = pending.pop(0)
            left = outside.total - outside.used
            if outside.count >= MAX_IMAGES or left <= 0:
                reason = "the version's image budget is used up"
                outside.skipped.extend(
                    Skip(code=ProblemCode.IMAGE_BUDGET, reason=reason, path=p) for p in batch
                )
                continue
            try:
                async with self.gateway.fetch_files(
                    source.url,
                    job.commit_sha,
                    batch,
                    max_bytes=left + outside.per_image,
                    refs=refs,
                    credential=credential,
                ) as folder:
                    outside.absent += await asyncio.to_thread(_read_images, folder, batch, outside)
            except (FilesOverBudgetError, RepositoryTooLargeError) as error:
                if isinstance(error, RepositoryTooLargeError) and not fits:
                    # A setting may trip before any file (the trees and index alone): then
                    # every half would too, so skip them all instead (#717).
                    tripped = await self._fetch_limit_tripped(
                        source, job.commit_sha, refs, credential
                    )
                    fits = tripped is None
                    if tripped is not None:
                        reason = _too_large(tripped)
                        outside.skipped.extend(
                            Skip(code=ProblemCode.TOO_LARGE, reason=reason, path=p)
                            for part in (batch, *pending)
                            for p in part
                        )
                        break
                # Referenced files are not all images: halve the batch to find the big ones.
                if len(batch) > 1:
                    half = len(batch) // 2
                    pending[:0] = [batch[:half], batch[half:]]
                else:
                    outside.skipped.append(
                        Skip(code=ProblemCode.TOO_LARGE, reason=_too_large(error), path=batch[0])
                    )
        return outside

    async def _fetch_limit_tripped(
        self,
        source: ImportSource,
        commit_sha: str,
        refs: Sequence[str],
        credential: Credential | None,
    ) -> RepositoryTooLargeError | None:
        """Fetch none of the commit's files; return the fetch limit that trips anyway, if one does.

        Args:
            source: The library's settings.
            commit_sha: The commit.
            refs: Full ref names to try when a bare SHA is refused.
            credential: The library's credential, if any.

        Returns:
            The error of the setting that trips without a file, or ``None`` when none does (a
            ``FilesOverBudgetError`` too: no file has no budget to go over, so none tripped).
        """
        try:
            async with self.gateway.fetch_files(
                source.url, commit_sha, (), max_bytes=0, refs=refs, credential=credential
            ):
                return None
        except RepositoryTooLargeError as error:
            return error
        except FilesOverBudgetError:
            return None

    async def _articles(
        self,
        checkout: _Checkout,
        library: str,
        ref: str,
        paths: Sequence[str],
        source: ImportSource,
        chunker: Chunker,
        progress: JobProgress,
    ) -> tuple[list[ImportedArticle], list[str]]:
        """Return the articles and the image paths they reference (first-seen order).

        One durable step per ``batch_files`` files. What a step returns is all that later steps
        and the progress depend on, so a replayed step leaves the job as the first run did.

        Args:
            checkout: The commit's checkout.
            library: The library ID.
            ref: The version's ref.
            paths: The selected files.
            source: The library's settings.
            chunker: Cuts with the chunking the import read first.
            progress: Where the job reports.

        Returns:
            The articles, and the image paths they reference (at most ``MAX_WANTED_IMAGES``).
        """
        total, config_hash = len(paths), chunker.config_hash
        await progress.report(done=0, total=total)
        articles: list[_Article] = []
        chunks: dict[str, tuple[ArticleChunk, ...]] = {}
        stored: set[str] = set()
        used = taken = 0
        for start in range(0, total, self.batch_files):
            files = paths[start : start + self.batch_files]
            batch = await self.checkpoints.step(
                f"parse and chunk files {start + 1}-{start + len(files)}",
                partial(
                    self._batch,
                    checkout,
                    _BatchInput(
                        paths=files,
                        first=start,
                        total=total,
                        used=used,
                        known=dict(chunks),
                        source=source,
                        config_hash=config_hash,
                        chunker=chunker,
                        library=library,
                        ref=ref,
                    ),
                    progress,
                ),
            )
            used = batch.used
            for path, code, reason in batch.problems:
                await progress.problem(path, code, reason)
            articles.extend(batch.articles)
            chunks |= {a.imported.blob_sha: a.imported.chunks for a in batch.articles}
            stored |= batch.stored
            taken += batch.taken
            await progress.report(done=start + len(files), total=total)
            await progress.chunking(
                chunked=len(chunks.keys() - stored),
                reused=sum(article.imported.blob_sha in stored for article in articles),
            )
            await progress.parsing(parsed=len(articles) - taken, taken=taken)
        wanted = list(dict.fromkeys(image for article in articles for image in article.images))
        if len(wanted) > MAX_WANTED_IMAGES:
            reason = f"{len(wanted) - MAX_WANTED_IMAGES} more images are referenced; not looked at"
            await progress.problem("", ProblemCode.TRUNCATED, reason)
        return [article.imported for article in articles], wanted[:MAX_WANTED_IMAGES]

    async def _batch(
        self, checkout: _Checkout, given: _BatchInput, progress: JobProgress
    ) -> _Batch:
        """Read some files; parse the ones not stored before, chunk the blobs not chunked before.

        A file an earlier import stored at the same path with the same parser is not parsed: its
        title, front matter and text are taken as stored, its tags derived again.

        Args:
            checkout: The commit's checkout.
            given: The batch's files and what the steps before it fixed.
            progress: Where the job reports.

        Returns:
            The batch's articles, problems and counts.
        """
        folder = await checkout.folder()
        read, used = await self._converted(folder, *await self._read(folder, given, progress))
        files = [
            (path, sha)
            for path, sha, _ in (r for r in read if not isinstance(r, Skip))
            if not needs_conversion(path)  # its key is not its blob: it is converted again
        ]
        found = await self._stored(given.library, given.ref, files)
        loaded, problems = _parse(given.paths, read, found)
        known = given.known
        asked = [sha for sha in dict.fromkeys(sha for _, sha, _ in loaded) if sha not in known]
        chunked: dict[str, tuple[ArticleChunk, ...]] = {}
        for start in range(0, len(asked), KNOWN_BATCH):
            chunked |= await self.index.known(given.config_hash, asked[start : start + KNOWN_BATCH])
        unknown: dict[str, ParsedArticle] = {}
        for _, blob_sha, parsed in loaded:
            if blob_sha not in known and blob_sha not in chunked:
                unknown.setdefault(blob_sha, parsed)
        cut, failed = await asyncio.to_thread(_cut, given.chunker, unknown)
        problems.extend(  # every path of a blob the chunker failed on is left out
            (_shown(path), ProblemCode.UNPARSABLE, failed[sha])
            for path, sha, _ in loaded
            if sha in failed
        )
        loaded = [file for file in loaded if file[1] not in failed]
        every = {**known, **chunked, **cut}
        tags = {
            path: imported_tags(path, parsed.tags, given.source.tag_rules)
            for path, _, parsed in loaded
        }
        return _Batch(
            articles=tuple(
                _Article(
                    imported=ImportedArticle(
                        path=path,
                        blob_sha=blob_sha,
                        title=parsed.title,
                        tags=tags[path].tags,
                        imported=tags[path],
                        front_matter=parsed.front_matter,
                        content=parsed.body,
                        chunks=every[blob_sha],
                    ),
                    images=parsed.images,
                )
                for path, blob_sha, parsed in loaded
            ),
            problems=tuple(problems),
            stored=frozenset(chunked),
            used=used,
            taken=sum((path, sha) in found for path, sha, _ in loaded),
        )

    async def _read(
        self, folder: Path, given: _BatchInput, progress: JobProgress
    ) -> tuple[list[tuple[str, str, str] | Skip], int]:
        """Read the batch's files: ``(path, blob SHA, text)`` or why skipped; the bytes used.

        Args:
            folder: The checkout's folder.
            given: The batch's files and the bytes the steps before it used.
            progress: Where the job reports.

        Returns:
            Each file's text or skip, and the bytes of text used so far.

        Raises:
            ImportTooLargeError: The text adds up to more than ``max_import_bytes``.
        """
        read: list[tuple[str, str, str] | Skip] = []
        used = given.used
        left = set(self.gateway.left_out(folder))
        for offset, path in enumerate(given.paths, 1):
            if path in left:
                result = Skip(code=ProblemCode.UNREADABLE, reason=_CASE_CLASH)
            else:
                result = await asyncio.to_thread(_load, folder, path, self.max_article_bytes)
            if isinstance(result, Skip):
                read.append(result)
            else:
                blob_sha, text, size = result
                used += size
                if used > self.max_import_bytes:
                    raise ImportTooLargeError(self.max_import_bytes)
                read.append((path, blob_sha, text))
            if offset < len(given.paths):  # the caller reports the last one, also on a replay
                await progress.report(done=given.first + offset, total=given.total)
        return read, used

    async def _converted(
        self, folder: Path, read: list[tuple[str, str, str] | Skip], used: int
    ) -> tuple[list[tuple[str, str, str | ParsedArticle] | Skip], int]:
        """Convert the files read in other markups into articles, keyed by what they depend on.

        The files their includes read count toward ``max_import_bytes`` too. A file no converter
        takes is skipped.

        Args:
            folder: The checkout's folder.
            read: Each file's ``(path, blob SHA, text)`` or skip.
            used: The bytes of text used so far.

        Returns:
            The same list, a converted file as ``(path, key, article)``, and the bytes used.

        Raises:
            ImportTooLargeError: The text adds up to more than ``max_import_bytes``.
        """
        result: list[tuple[str, str, str | ParsedArticle] | Skip] = []
        for item in read:
            if isinstance(item, Skip) or not needs_conversion(item[0]):
                result.append(item)
                continue
            path, _, text = item
            lowered = path.lower()
            converter = next((c for c in self.converters if lowered.endswith(c.suffixes)), None)
            if converter is None:
                reason = f"{_markup_name(path)} is not converted here"
                result.append(Skip(code=ProblemCode.UNREADABLE, reason=reason))
                continue
            files = _CheckoutFiles(folder=folder, limit=self.max_article_bytes)
            converted = await asyncio.to_thread(converter.convert, path, text, files)
            used += files.used
            if used > self.max_import_bytes:
                raise ImportTooLargeError(self.max_import_bytes)
            key = converted_key(path, text, files.read_files, converter.version)
            result.append((path, key, converted_article(path, converted)))
        return result, used

    async def _stored(
        self, library: str, ref: str, files: Sequence[tuple[str, str]]
    ) -> dict[tuple[str, str], ParsedArticle]:
        """Rebuild the articles earlier imports stored for these files, by ``(path, blob SHA)``.

        A file the store cannot answer for, or whose rebuild needs a parse, is left out.

        Args:
            library: The library ID.
            ref: The version being imported.
            files: ``(path, blob SHA)`` of each file read.

        Returns:
            The parsed articles, by ``(path, blob SHA)``.
        """
        if self.stored is None:
            return {}
        found: dict[tuple[str, str], ParsedArticle] = {}
        for start in range(0, len(files), KNOWN_BATCH):
            batch = files[start : start + KNOWN_BATCH]
            for article in await self.stored.find(library, ref, PARSER_VERSION, batch):
                if (parsed := article.parsed()) is not None:
                    found[article.path, article.blob_sha] = parsed
        return found


async def _same[T](value: T) -> T:
    """Return ``value``: a step whose result is fixed when the job first runs it.

    Args:
        value: The value.

    Returns:
        ``value``.
    """
    return value


def _parse(
    paths: Sequence[str],
    read: Sequence[tuple[str, str, str | ParsedArticle] | Skip],
    found: Mapping[tuple[str, str], ParsedArticle],
) -> tuple[list[tuple[str, str, ParsedArticle]], list[tuple[str, ProblemCode, str]]]:
    """Parse the files read, unless an earlier import stored them; list every file's problems.

    A file skipped while reading, or that cannot be parsed, is left out with a problem; an
    article imported with notes on its front matter is listed with them, and unexpanded Markdown
    includes are listed as markup problems. A converted (reStructuredText) file is taken as it
    is, its notes listed as markup problems too.

    Args:
        paths: The batch's files.
        read: Each file's ``(path, blob SHA or key, text or converted article)`` or why it was
            skipped, in ``paths`` order.
        found: What earlier imports stored, by ``(path, blob SHA)``.

    Returns:
        ``(path, blob SHA, article)`` of each article, and ``(path, code, reason)`` of each
        problem.
    """
    loaded: list[tuple[str, str, ParsedArticle]] = []
    problems: list[tuple[str, ProblemCode, str]] = []
    for path, result in zip(paths, read, strict=True):
        shown = _shown(path)
        if isinstance(result, Skip):
            problems.append((shown, result.code, result.reason))
            continue
        _, blob_sha, text = result
        code = ProblemCode.FRONT_MATTER
        if isinstance(text, ParsedArticle):
            parsed, code = text, ProblemCode.MARKUP
        else:
            parsed = found.get((path, blob_sha)) or _one_file(
                shown, partial(parse_article, path, text)
            )
        if isinstance(parsed, _Unparsable):  # the version imports without it
            problems.append((shown, ProblemCode.UNPARSABLE, parsed.reason))
            continue
        loaded.append((path, blob_sha, parsed))
        # The article is imported; the note is listed.
        problems.extend((shown, code, note) for note in parsed.problems)
        problems.extend(
            (shown, ProblemCode.MARKUP, note) for note in markdown_include_problems(parsed.body)
        )
    return loaded, problems


def _shown(path: str) -> str:
    """A path as a job lists it: a name that is not valid UTF-8 gets replacement characters.

    Args:
        path: The file's path, maybe with surrogate escapes.

    Returns:
        A printable path.
    """
    return path.encode(errors="replace").decode()


def _cut(
    chunker: Chunker, articles: Mapping[str, ParsedArticle]
) -> tuple[dict[str, tuple[ArticleChunk, ...]], dict[str, str]]:
    """Cut articles into chunks (CPU-bound: call it in a thread).

    An article the chunker fails on is that file's problem, not the version's: it is left out
    and the others are cut (#430).

    Args:
        chunker: The configured chunker.
        articles: The articles to cut, by blob SHA.

    Returns:
        Their chunks, by blob SHA; and why each article the chunker failed on was left out.
    """
    chunks: dict[str, tuple[ArticleChunk, ...]] = {}
    failed: dict[str, str] = {}
    for sha, article in articles.items():
        cut = _one_file(article.path, partial(_chunks_of, chunker, article))
        if isinstance(cut, _Unparsable):
            failed[sha] = cut.reason
        else:
            chunks[sha] = cut
    return chunks, failed


def _chunks_of(chunker: Chunker, article: ParsedArticle) -> tuple[ArticleChunk, ...]:
    """Cut one article.

    Args:
        chunker: The configured chunker.
        article: The article.

    Returns:
        Its chunks.
    """
    return tuple(chunker.chunk(article))


@dataclass(frozen=True, slots=True, kw_only=True)
class _Unparsable:
    """Why one file could not be parsed or chunked."""

    reason: str
    """The job problem's reason: the error's type only, never the file's text."""


def _one_file[T](path: str, work: Callable[[], T]) -> T | _Unparsable:
    """Parse or chunk one file; an error there is that file's problem, not the version's (#430).

    Running out of memory is not about one file: it is raised, and fails the import.

    Args:
        path: The file's repository path, for the log.
        work: The parse or the cut.

    Returns:
        What ``work`` returned, or why it failed.

    Raises:
        MemoryError: ``work`` ran out of memory.
    """
    try:
        return work()
    except MemoryError:
        raise
    except Exception as error:  # one file's problem: listed on the job, the rest is imported
        log.warning("parsing or chunking %s failed", path, exc_info=True)
        return _Unparsable(reason=f"could not be parsed or chunked: {type(error).__name__}")


async def _activate(
    versions: VersionPublisher,
    index: ChunkIndex,
    tag_locks: LibraryLocks,
    library: str,
    manifest_id: str,
) -> None:
    """Give the manifest its library's manual tags, chunks included, then activate it.

    Last, so a tag set while the version was stored and indexed counts too.

    Args:
        versions: Publishes the version.
        index: Where the chunks' tags are refreshed.
        tag_locks: The library's tag lock.
        library: The library ID.
        manifest_id: The pending manifest.
    """
    async with tag_locks.of(library):
        tagged = await versions.apply_manual_tags(manifest_id)
        if tagged:
            await index.retag(manifest_id, tagged)
        await versions.activate(manifest_id)


async def _discard_shielded(
    versions: VersionPublisher, index: ChunkIndex, library: str, manifest_id: str | None
) -> None:
    """Discard what a failed publish left pending; the cancellation that got here cannot stop it.

    Run as a task of its own and shielded, so that the clean-up is not cut short. A failing
    clean-up is logged, never hides the cause.

    Args:
        versions: Discards the pending manifests.
        index: Discards the pending chunks.
        library: The library ID.
        manifest_id: Only this manifest's; ``None`` for all of the library's.
    """

    async def discard() -> None:
        """Discard, logging a failure instead of raising it."""
        try:
            await _discard_pending(versions, index, library, manifest_id)
        except Exception:
            log.exception("could not discard the pending import of %s", library)

    cleanup = asyncio.ensure_future(discard())
    _cleanups.add(cleanup)
    cleanup.add_done_callback(_cleanups.discard)
    await asyncio.shield(cleanup)


def _full_refs(kind: RefKind, name: str) -> list[str]:
    """Name the full ref a server may be asked for instead of a bare SHA.

    Args:
        kind: What the ref is.
        name: The ref's name.

    Returns:
        ``refs/tags/<name>`` or ``refs/heads/<name>``; nothing for a commit.
    """
    prefix = {RefKind.TAG: "refs/tags/", RefKind.BRANCH: "refs/heads/"}.get(kind)
    return [] if prefix is None else [prefix + name]


_cleanups: set[asyncio.Future[None]] = set()  # the loop holds tasks weakly


@dataclass(slots=True, kw_only=True)  # conventions: allow-mutable-dataclass -- fetched lazily
class _Checkout:
    """The commit's files, fetched when a step first needs them, removed with ``stack``."""

    fetch: Callable[[], AbstractAsyncContextManager[Path]]
    """Fetches the commit's files."""
    stack: AsyncExitStack
    """Removes the folder when the import is done."""
    fetched: Path | None = None
    """The folder, once fetched."""

    async def folder(self) -> Path:
        """Fetch the commit the first time; later calls return the same folder.

        Returns:
            The folder of the checked-out files.
        """
        if self.fetched is None:
            self.fetched = await self.stack.enter_async_context(self.fetch())
        return self.fetched


async def _list(gateway: GitGateway, checkout: _Checkout, source: ImportSource) -> list[str]:
    """List the selected files of the checkout, with the ones it left out (``_read`` skips them).

    Args:
        gateway: Says which files the checkout left out.
        checkout: The commit's checkout.
        source: The library's settings.

    Returns:
        The selected files, sorted.

    Raises:
        CheckoutUnreadableError: A folder of the checkout could not be listed.
    """
    # Only the walk of the checkout is `checkout_unreadable`; a fetch that fails on the disk
    # (full, out of file handles) fails as itself.
    folder = await checkout.folder()
    left = [path for path in gateway.left_out(folder) if source.selection.selects(path)]
    try:
        return sorted([*await asyncio.to_thread(_selected_files, folder, source.selection), *left])
    except OSError as error:
        raise CheckoutUnreadableError from error


@dataclass(frozen=True, slots=True, kw_only=True)
class _BatchInput:
    """What one parse-and-chunk step needs, all of it fixed by the steps before it."""

    paths: Sequence[str]
    """The files of this step, in order."""
    first: int
    """How many files the steps before this one took."""
    total: int
    """How many files the import takes in all."""
    used: int
    """Bytes of text taken by the steps before this one."""
    known: Mapping[str, tuple[ArticleChunk, ...]]
    """Chunks of the blobs the steps before this one took."""
    source: ImportSource
    """The library's settings."""
    config_hash: str
    """The chunker's ``config_hash``."""
    chunker: Chunker
    """Cuts with the chunking the import read first."""
    library: str
    """The library ID."""
    ref: str
    """The version's ref."""


@dataclass(frozen=True, slots=True, kw_only=True)
class _Article:
    """An article of a step, with the images it references."""

    imported: ImportedArticle
    """The article."""
    images: tuple[str, ...]
    """The repository paths of the images it references."""


@dataclass(frozen=True, slots=True, kw_only=True)
class _Batch:
    """The durable result of one parse-and-chunk step."""

    articles: tuple[_Article, ...]
    """The step's articles."""
    problems: tuple[tuple[str, ProblemCode, str], ...]
    """``(path, code, reason)`` of each file skipped or imported with a note."""
    stored: frozenset[str]
    """Blobs whose chunks an earlier import had stored."""
    used: int
    """Bytes of text taken by this step and the ones before it."""
    taken: int = 0
    """Articles not parsed: taken as an earlier import had stored them."""


@dataclass(frozen=True, slots=True, kw_only=True)
class DiscardInterruptedImportUseCase:
    """Implements ``ports.driven.RecoveryHook`` for ``IMPORT_JOB``."""

    versions: VersionPublisher
    """Discards the pending manifests."""
    index: ChunkIndex
    """Discards the pending chunks."""

    async def __call__(self, job: Job, /) -> None:
        """Drop what the interrupted run stored; a library has one running import at a time.

        Args:
            job: The interrupted import.
        """
        await _discard_pending(self.versions, self.index, job.library, None)


async def _discard_pending(
    versions: VersionPublisher, index: ChunkIndex, library: str, manifest_id: str | None
) -> None:
    """Delete the pending chunks, then the pending manifests (the order matters, see the port).

    Both are attempted whatever happens to the first; the first error is raised afterwards.

    Args:
        versions: Discards the pending manifests.
        index: Discards the pending chunks.
        library: The library ID.
        manifest_id: Only this manifest's; ``None`` for all of the library's.
    """
    errors: list[Exception] = []
    for discard in (index.discard, versions.discard):
        try:
            await discard(manifest_id=manifest_id, library=library)
        except Exception as error:
            log.exception("discarding pending data of %s failed", library)
            errors.append(error)
    if errors:
        raise errors[0]


def _selected_files(folder: Path, selection: PathSelection) -> list[str]:
    """List the checked-out files the library takes, repository-relative, sorted.

    A folder that cannot be listed raises, so that a version is never published without it.

    Args:
        folder: The checkout's folder.
        selection: The library's paths.

    Returns:
        The selected files.
    """

    def fail(error: OSError) -> None:
        """Raise a listing error (``error`` itself) instead of letting ``os.walk`` skip the folder.

        Args:
            error: Why a folder could not be listed.
        """
        raise error

    found = []
    # symlinked folders are listed in `dirs`, not entered
    for root, dirs, files in os.walk(folder, onerror=fail):
        dirs[:] = [d for d in dirs if d != ".git"]
        for name in files:
            path = (Path(root) / name).relative_to(folder).as_posix()
            if selection.selects(path):
                found.append(path)
    return sorted(found)


@dataclass(slots=True, kw_only=True)  # conventions: allow-mutable-dataclass -- spent on import
class _ImageBudget:
    """What the images of one version may still take; the images turned away, with why."""

    per_image: int
    """The most bytes one image may have."""
    total: int
    """The most bytes the version's images may add up to."""
    count: int = 0
    """Images taken so far."""
    used: int = 0
    """Bytes the images taken so far add up to."""
    images: list[ImportedImage] = field(default_factory=list)
    """The images taken."""
    skipped: list[Skip | _Missing] = field(default_factory=list)
    """The images turned away, with why."""
    absent: list[str] = field(default_factory=list)
    """Wanted paths the folder read did not have."""


@dataclass(frozen=True, slots=True, kw_only=True)
class _Instructions:
    """What the instruction-file step found: the files kept, the ones turned away."""

    files: tuple[ImportedInstruction, ...] = ()
    """The files read, in the order looked for."""
    skipped: tuple[Skip, ...] = ()
    """The files that exist but cannot be kept, with why."""
    failure: str | None = None
    """Why none could be read at all (the error's class only), listed as a job problem."""


def _instructions_of(paths: Sequence[str], found: Mapping[str, FetchedFile]) -> _Instructions:
    """Decode the instruction files read; a missing one is not a problem.

    One that could not be read (too big, not a regular file, a link that leads nowhere usable)
    or is not text is turned away. The text is decoded as an article's is and kept verbatim: it
    is untrusted, and retrieval frames it as such.

    Args:
        paths: The repository paths looked for, in order.
        found: What the reader returned for them.

    Returns:
        What was kept and what was turned away.
    """
    files: list[ImportedInstruction] = []
    skipped: list[Skip] = []
    for path in paths:
        read = found.get(path)
        if read is None or (read.data is None and read.problem is None):
            continue
        if read.data is None:
            code = read.code or ProblemCode.UNREADABLE
            skipped.append(Skip(code=code, reason=read.problem or "unreadable", path=path))
            continue
        text = _decode(read.data)
        if isinstance(text, Skip):
            skipped.append(replace(text, path=path))
        else:
            files.append(ImportedInstruction(path=path, content=text))
    return _Instructions(files=tuple(files), skipped=tuple(skipped))


@dataclass(frozen=True, slots=True, kw_only=True)
class _Missing:
    """The repository has no file at this path (at the commit)."""

    path: str
    """The referenced path."""
    code: ProblemCode = ProblemCode.MISSING_IMAGE
    """Always ``missing_image``."""
    reason: str = "no such file in the repository at this commit"
    """Why it is listed."""


def _through_a_link(folder: Path, path: str) -> bool:
    """Whether any directory on the way to ``path`` is a symlink (it could lead out of ``folder``).

    ``_read`` only refuses a link as the last component. Git is run with ``core.symlinks=false``,
    so a real checkout holds none; this keeps a checkout that does from reading the host's files.

    Args:
        folder: The checkout's folder.
        path: A repository path.

    Returns:
        True when a folder on the way is a symlink.
    """
    current = folder
    for part in path.split("/")[:-1]:
        current /= part
        try:
            if stat.S_ISLNK(current.lstat().st_mode):
                return True
        except OSError:
            return False  # absent: the read reports it
    return False


def _too_large(error: FilesOverBudgetError | RepositoryTooLargeError) -> str:
    """Why an image outside the selection was not fetched: its budget, or the limit that tripped.

    Args:
        error: What ``fetch_files`` raised for that one image.

    Returns:
        The skip's reason, naming the setting when a setting's limit tripped (#703). It makes no
        promise: raising that setting may still leave an image over ``EXACTDOCS_MAX_IMAGE_BYTES``.
    """
    if isinstance(error, FilesOverBudgetError):
        return "larger than what is left of the version's image budget"
    return f"over the fetch limit {error.setting}"


def _read_images(folder: Path, paths: Sequence[str], budget: _ImageBudget) -> list[str]:
    """Read the images that exist in ``folder`` into ``budget``; return the paths it lacks.

    A file that is not a plain file, too big, not an allowed image by its content, or over the
    version's budget is turned away (``budget.skipped``) and the rest goes on. Content is
    hashed with git's blob rule, like articles.

    Args:
        folder: The checkout's folder.
        paths: The image paths wanted.
        budget: What the images may still take; filled in place.

    Returns:
        The paths the folder lacks.
    """
    absent: list[str] = []
    for path in paths:
        try:
            if _through_a_link(folder, path):
                budget.skipped.append(
                    Skip(code=ProblemCode.NOT_A_FILE, reason="not a regular file", path=path)
                )
                continue
            data = _read(folder / path, budget.per_image)
        except FileNotFoundError, NotADirectoryError:
            absent.append(path)
            continue
        except OSError:
            budget.skipped.append(Skip(code=ProblemCode.UNREADABLE, reason="unreadable", path=path))
            continue
        if isinstance(data, Skip):
            budget.skipped.append(replace(data, path=path))
        elif (kind := sniff_image(data)) is None:
            reason = "not a PNG, JPEG, GIF, WebP or SVG image"
            budget.skipped.append(Skip(code=ProblemCode.NOT_AN_IMAGE, reason=reason, path=path))
        elif budget.count >= MAX_IMAGES or budget.used + len(data) > budget.total:
            reason = "the version's image budget is used up"
            budget.skipped.append(Skip(code=ProblemCode.IMAGE_BUDGET, reason=reason, path=path))
        else:
            budget.count += 1
            budget.used += len(data)
            budget.images.append(
                ImportedImage(path=path, blob_sha=git_blob_sha(data), content_type=kind, data=data)
            )
    return absent


def _readme(folder: Path, limit: int) -> ReadmeSummary:
    """Summarize the root README (``README.md``, else ``README.mdx``); nothing if there is none.

    It is read whatever the path selection says (the git gateway always fetches it) and is as
    untrusted as any article. A README that is a symlink, not a plain file, too big or not
    UTF-8 counts as absent (the first of the two names that exists decides). This never raises:
    the summary is a nicety and must not fail an import whose articles are fine.

    Args:
        folder: The checkout's folder.
        limit: The most bytes the README may have.

    Returns:
        Its title and description; empty when there is none.
    """
    for name in ("README.md", "README.mdx"):
        try:
            data = _read(folder / name, limit)
            return ReadmeSummary() if isinstance(data, Skip) else readme_summary(data.decode())
        except FileNotFoundError:
            continue
        except Exception:
            log.exception("could not summarize the README of a checkout")
            return ReadmeSummary()
    return ReadmeSummary()


def _root_files(folder: Path, limit: int) -> tuple[ReadmeSummary, _Context7Read]:
    """Read the root README and ``context7.json`` of a checkout; never raises.

    Args:
        folder: The checkout's folder.
        limit: The most bytes the README may have.

    Returns:
        The README's summary and what reading ``context7.json`` gave.
    """
    return _readme(folder, limit), _context7(folder)


@dataclass(frozen=True, slots=True, kw_only=True)
class _Context7Read:
    """The root ``context7.json`` of a checkout: parsed, or why it is ignored, or neither."""

    config: Context7Config | None = None
    """The parsed file; ``None`` when there is none or it is ignored."""
    warning: str | None = None
    """Why the file is ignored; ``None`` when it is not."""

    def notes(self) -> tuple[str, ...]:
        """Why the file is ignored, or what was left out of it.

        Returns:
            The warning, else the parsed file's notes.
        """
        return (self.warning,) if self.warning else (self.config.notes if self.config else ())


def _context7(folder: Path) -> _Context7Read:
    """Read and parse the root ``context7.json``; nothing if there is none. Never raises.

    Like the README it is read whatever the selection says and is untrusted. A file that is
    not a plain file, too big or not a valid ``context7.json`` gives a warning and is ignored.

    Args:
        folder: The checkout's folder.

    Returns:
        The parsed file, or why it is ignored.
    """
    try:
        data = _read(folder / CONTEXT7_FILE, CONTEXT7_MAX_BYTES)
        if isinstance(data, Skip):
            return _Context7Read(warning=str(InvalidContext7Error(data.reason)))
        return _Context7Read(config=parse_context7(data))
    except FileNotFoundError:
        return _Context7Read()
    except InvalidContext7Error as error:
        return _Context7Read(warning=str(error))
    except Exception:
        log.exception("could not read the context7.json of a checkout")
        return _Context7Read(warning=str(InvalidContext7Error("it could not be read")))


async def _fetch_context7(
    tree: RepositoryTree | None,
    repository: RepositoryUrl,
    resolved: ResolvedRef,
    credential: Credential | None,
    *,
    busy_raises: bool = False,
) -> _Context7Read:
    """Read only the root ``context7.json`` of the pinned commit; raises only when told to.

    The file is a pre-fill: whatever goes wrong (the remote, every preview slot busy for longer
    than a preview waits, the disk) is a warning and adding or previewing goes on without it,
    except that ``busy_raises`` lets ``PreviewBusyError`` through. Without a tree (a module
    built with no git) there is no file.

    Args:
        tree: Reads the file; None: there is none.
        repository: The repository.
        resolved: The pinned ref.
        credential: The library's credential, if any.
        busy_raises: Let ``PreviewBusyError`` through instead of a warning.

    Returns:
        The parsed file, or why it is ignored.

    Raises:
        PreviewBusyError: No preview slot was free in time, with ``busy_raises``.
    """
    if tree is None:
        return _Context7Read()
    try:
        found = await tree.read_file(
            repository,
            resolved.commit_sha,
            CONTEXT7_FILE,
            max_bytes=CONTEXT7_MAX_BYTES,
            refs=_full_refs(resolved.kind, resolved.name),
            credential=credential,
        )
    except PreviewBusyError:
        if busy_raises:
            raise
        reason = "it was not read, every preview slot is busy; try again shortly"
    except DomainError as error:
        log.warning("could not fetch context7.json: %s", type(error).__name__)
        reason = f"it could not be fetched: {error}"
    except Exception:
        log.exception("could not read context7.json")
        reason = "it could not be read"
    else:
        return _context7_of(found)
    return _Context7Read(warning=str(InvalidContext7Error(reason)))


def _context7_of(found: FetchedFile) -> _Context7Read:
    """Parse a fetched ``context7.json``.

    Args:
        found: What the tree read.

    Returns:
        The parsed file, or why it is ignored; nothing when the commit has none.
    """
    if found.problem is not None:
        return _Context7Read(warning=str(InvalidContext7Error(found.problem)))
    if found.data is None:
        return _Context7Read()
    try:
        return _Context7Read(config=parse_context7(found.data))
    except InvalidContext7Error as error:
        return _Context7Read(warning=str(error))


@dataclass(frozen=True, slots=True, kw_only=True)
class Skip:
    """Why a file is left out of the version (never echoes its content)."""

    code: ProblemCode
    """What kind of problem it is."""
    reason: str
    """Why, in words for users."""
    path: str = ""
    """The file's repository path, once known."""


def _markup_name(path: str) -> str:
    """Name an article's markup in words for users.

    Args:
        path: The article's repository path.

    Returns:
        ``reStructuredText`` or ``AsciiDoc``.
    """
    return "reStructuredText" if is_restructuredtext(path) else "AsciiDoc"


@dataclass(slots=True, kw_only=True)  # conventions: allow-mutable-dataclass -- counts what it read
class _CheckoutFiles:
    """Implements ``IncludedFiles`` over the checkout: the files one article's includes read.

    Each file is read as an article is (a plain file, decoded the same way, at most ``limit``
    bytes); together they may take at most ``limit`` bytes and ``MAX_INCLUDES`` files. A file
    outside the checkout (the selected paths) is not fetched.
    """

    folder: Path
    """The checkout's folder."""
    limit: int
    """The most bytes one file, and all of them together, may have."""
    read_files: list[tuple[str, str]] = field(default_factory=list)
    """``(path, text)`` of every file read, in order."""
    used: int = 0
    """Bytes read."""

    def read(self, path: str) -> str | IncludeRefused:
        """Return a file's text, or why it is not read; see the ``IncludedFiles`` port.

        Args:
            path: A repository path.

        Returns:
            The text, or the refusal.
        """
        refused = self._refused(path)
        loaded = _load(self.folder, path, self.limit) if refused is None else None
        if isinstance(loaded, Skip):
            refused = loaded.reason
        elif loaded is not None and self.used + loaded[2] > self.limit:
            refused = f"includes add up to more than {self.limit} bytes"
        if refused is not None or not isinstance(loaded, tuple):
            return IncludeRefused(reason=refused or "unreadable")
        _, text, size = loaded
        self.used += size
        self.read_files.append((path, text))
        return text

    def _refused(self, path: str) -> str | None:
        """Say why a file is not even looked at: too many included already, absent, a link.

        Args:
            path: A repository path.

        Returns:
            The reason, or None when it may be read.
        """
        if len(self.read_files) >= MAX_INCLUDES:
            return f"more than {MAX_INCLUDES} files included"
        try:
            if _through_a_link(self.folder, path):
                return "not a regular file"
            if not (self.folder / path).is_file():
                return "not among the imported files"
        except OSError:
            return "unreadable"
        return None


def _load(folder: Path, path: str, limit: int) -> tuple[str, str, int] | Skip:
    """Read and decode one file, or say why it is skipped.

    Returns the blob SHA, the text and the byte size. A file over ``limit`` bytes is not read
    at all. Anything that is not a plain file (a symlink could point outside the checkout) or not
    readable is skipped, as is text that no supported encoding decodes.
    The blob SHA is hashed from the checked-out bytes, which equals git's because the
    ``GitGateway`` must check files out verbatim (no eol or filter conversion).
    Chunk sets are reused by blob SHA, so changing ``_decode`` leaves already-imported blobs
    with their old text until they change; a UTF-8 BOM is stripped now (``utf-8-sig``), so
    blobs imported before that may still carry U+FEFF in their chunks.

    Args:
        folder: The checkout's folder.
        path: The file's repository path.
        limit: The most bytes it may have.

    Returns:
        The blob SHA, the text and the byte size, or why it is skipped.
    """
    try:
        path.encode()
    except UnicodeEncodeError:
        return Skip(code=ProblemCode.BAD_FILE_NAME, reason="file name is not valid UTF-8")
    try:
        data = _read(folder / path, limit)
    except OSError:
        return Skip(code=ProblemCode.UNREADABLE, reason="unreadable")
    if isinstance(data, Skip):
        return data
    text = _decode(data)
    if isinstance(text, Skip):
        return text
    return git_blob_sha(data), text, len(data)


def _decode(data: bytes) -> str | Skip:
    """UTF-8, else UTF-16/32 announced by a BOM, else Windows-1252; NUL bytes mean binary.

    Windows-1252 stands in for Latin-1 (it is a superset where text lives); bytes it leaves
    undefined, or more than 2% control characters, make the file undecodable. Not detected:
    UTF-16/32 without a BOM (reported as binary, or imported as mojibake when it has no NULs),
    and other legacy charsets (CJK, Cyrillic) that happen to pass as Windows-1252. A real
    charset detector is not worth a dependency.

    Args:
        data: The file's bytes.

    Returns:
        The text, or why it is skipped.
    """
    for bom, codec in _BOMS:
        if data.startswith(bom):
            try:
                return data.decode(codec)
            except UnicodeDecodeError:
                return Skip(code=ProblemCode.UNDECODABLE, reason=_NOT_TEXT)
    if b"\0" in data:
        return Skip(code=ProblemCode.BINARY, reason="binary file")
    with suppress(UnicodeDecodeError):
        return data.decode("utf-8-sig")
    with suppress(UnicodeDecodeError):
        text = data.decode("cp1252")
        controls = sum(c < " " and c not in "\t\n\r\f" for c in text)
        if controls <= len(text) * MAX_CONTROL_RATIO:
            return text
    return Skip(code=ProblemCode.UNDECODABLE, reason=_NOT_TEXT)


def _read(file: Path, limit: int) -> bytes | Skip:
    """Return the bytes of a plain file of up to ``limit`` bytes, else why it is skipped.

    Args:
        file: The file.
        limit: The most bytes it may have.

    Returns:
        Its bytes, or why it is skipped.
    """
    too_big = Skip(code=ProblemCode.TOO_LARGE, reason=f"larger than {limit} bytes")
    not_a_file = Skip(code=ProblemCode.NOT_A_FILE, reason="not a regular file")
    info = file.lstat()
    if not stat.S_ISREG(info.st_mode):
        return not_a_file
    if info.st_size > limit:
        return too_big
    with _open_plain(file) as handle:
        if not stat.S_ISREG(os.fstat(handle.fileno()).st_mode):  # swapped since lstat
            return not_a_file
        data = handle.read(limit + 1)
    return data if len(data) <= limit else too_big


@contextmanager
def _open_plain(file: Path) -> Generator[BinaryIO]:
    """Open for reading without following a symlink; the descriptor is always closed.

    Args:
        file: The file.

    Yields:
        The binary file object.
    """
    fd = os.open(file, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    try:
        handle = os.fdopen(fd, "rb")
    except BaseException:
        os.close(fd)
        raise
    with handle:
        yield handle


async def _refuse_while_importing(jobs: JobRepository, library: str, version: str | None) -> None:
    """Raise ``ImportInProgressError`` when an import of the library (or version) is unfinished.

    Check, then remove. An import queued in between can only come from a sync (E9-01) and is
    queued as a ``refresh`` job: it fails at store time if the version is gone, and a removal
    that comes after the store deletes its pending manifest, so it cannot re-create the version.
    An ``import`` job for a library that was removed fails at store time (no library).

    Args:
        jobs: Where jobs are stored.
        library: The library ID.
        version: The version being removed; ``None`` for the whole library.

    Raises:
        ImportInProgressError: An import of it is queued or running.
    """
    for job in await jobs.list_unfinished_for_library(library):
        if (
            job.kind in LIBRARY_KINDS  # re-processes every version, this one too
            or (job.kind in IMPORT_KINDS and (version is None or job.version == version))
        ):
            raise ImportInProgressError(library, version)


async def _queue_collection(
    jobs: JobRepository, enqueue_job: EnqueueJob, removed: Removed
) -> str | None:
    """Queue the job that frees the content; the removal itself is done, so never raise.

    A collection already waiting for the library will see this removal too: reuse it.

    Args:
        jobs: Where jobs are stored.
        enqueue_job: Queues the collection.
        removed: What the catalog removed.

    Returns:
        The collection job's ID; ``None`` when it could not be queued.
    """
    try:
        for job in await jobs.list_unfinished_for_library(removed.library):
            if job.kind == COLLECT_JOB and job.state is JobState.QUEUED:
                return job.id
        job = await enqueue_job(EnqueueJobCommand(kind=COLLECT_JOB, library=removed.library))
    except Exception:
        log.exception("could not queue the collection after removing %s", removed.library)
        return None
    return job.id


async def _forget_chunks(index: ChunkIndex, removed: Removed) -> None:
    """Drop the removed manifests' chunks now; if it fails the collection job sweeps them.

    Args:
        index: Where the chunks are.
        removed: What the catalog removed.
    """
    try:
        await index.remove(removed.manifest_ids)
    except Exception:
        log.exception("could not remove the chunks of %s", removed.library)


@dataclass(frozen=True, slots=True, kw_only=True)
class TagArticleUseCase:
    """Implements ``ports.driving.TagArticle``.

    The catalog re-tags its manifests, then the chunk index gets the same tags. The library's
    lock (``locks``, shared with the importer) keeps that pair whole against an import that
    re-tags the manifest it is about to activate: otherwise the older of two writes could land
    last in the chunk index. On SQLite one process runs the jobs and serves the API, so
    ``TagLocks`` is enough; processes sharing a PostgreSQL database share an advisory lock.
    """

    tags: ManualTagStore
    """Where manual tags are kept."""
    index: ChunkIndex
    """Where the chunks' tags are refreshed."""
    locks: LibraryLocks
    """The library's tag lock, shared with the importer."""
    access: AccessPolicy
    """Decides what the caller may do with the library."""

    async def __call__(self, command: TagArticleCommand) -> TaggedArticle:
        """Store the tags, then copy every touched article's tags onto its chunks.

        Args:
            command: The library, the article path and its new manual tags.

        Returns:
            The path with its manual tags now.
        """
        await _require(self.access, command.library, Access.CONTRIBUTE)
        async with self.locks.of(command.library):
            tagged = await self.tags.set_tags(command.library, command.path, command.tags)
            for manifest_id, articles in tagged.retagged.items():
                await self.index.retag(manifest_id, articles)
        return TaggedArticle(library=tagged.library, path=tagged.path, tags=list(tagged.tags))


@dataclass(frozen=True, slots=True, kw_only=True)
class RemoveVersionUseCase:
    """Implements ``ports.driving.RemoveVersion``."""

    jobs: JobRepository
    """Where jobs are stored."""
    removals: Removals
    """Removes the version from the catalog."""
    index: ChunkIndex
    """Where the version's chunks are removed."""
    enqueue_job: EnqueueJob
    """Queues the collection."""
    access: AccessPolicy
    """Decides what the caller may do with the library."""

    async def __call__(self, command: RemoveVersionCommand) -> RemovalResult:
        """Refuse during an import of the version, remove it from the catalog, then clean up.

        Args:
            command: The library and the version.

        Returns:
            What was removed, the default version now and the collection job.
        """
        await _require(self.access, command.library, Access.ADMINISTER)
        library = command.library.lower()  # library IDs are stored lower-case
        await _refuse_while_importing(self.jobs, library, command.ref)
        removed = await self.removals.remove_version(library, command.ref)
        await self.jobs.delete_for(library, command.ref)  # its history is not a state any more
        await _forget_chunks(self.index, removed)
        return RemovalResult(
            library=removed.library,
            ref=removed.ref,
            default_version=removed.default_ref,
            collection_job_id=await _queue_collection(self.jobs, self.enqueue_job, removed),
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class RemoveLibraryUseCase:
    """Implements ``ports.driving.RemoveLibrary``."""

    jobs: JobRepository
    """Where jobs are stored."""
    removals: Removals
    """Removes the library from the catalog."""
    index: ChunkIndex
    """Where the library's chunks are removed."""
    enqueue_job: EnqueueJob
    """Queues the collection."""
    vault: CredentialVault
    """Where the library's credential is forgotten."""
    schedules: AutoSyncStore
    """Where the library's schedule is forgotten."""
    switch: ScheduleSwitch
    """Turns the tick off once no library has a schedule."""
    webhooks: WebhookSecrets
    """Where the library's webhook secret is forgotten."""
    deliveries: WebhookDeliveries
    """Where the library's webhook deliveries are forgotten."""
    access: AccessPolicy
    """Decides what the caller may do with the library."""

    async def __call__(self, command: RemoveLibraryCommand) -> RemovalResult:
        """Refuse during any import of the library, remove it from the catalog, then clean up.

        Args:
            command: The library.

        Returns:
            What was removed and the collection job.
        """
        await _require(self.access, command.library, Access.OWN)
        library = command.library.lower()
        await _refuse_while_importing(self.jobs, library, None)
        removed = await self.removals.remove_library(library)
        await self.jobs.delete_for(library)
        await self.vault.delete(library)  # the removed library's token or key goes with it
        await self.schedules.delete(library)  # and its scheduled check
        await self.webhooks.delete(library)  # and its webhook secret
        await self.deliveries.delete_for(library)
        await _switch_to_need(self.schedules, self.switch)
        await _forget_chunks(self.index, removed)
        return RemovalResult(
            library=removed.library,
            ref=None,
            default_version=None,
            collection_job_id=await _queue_collection(self.jobs, self.enqueue_job, removed),
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class CollectGarbageUseCase:
    """Implements ``ports.driven.JobHandler`` for ``COLLECT_JOB``.

    Runs each domain's collector in order (the catalog first: retrieval keeps what the catalog
    still knows), then fails the job if any collector failed, after the others had their turn.
    Chunk IDs of collected manifests are not kept as tombstones yet: a stale ID older than the
    grace period answers ``not_found`` instead of ``stale_chunk`` (see docs/plan/e7-mcp.md, E7-03).
    """

    collectors: Sequence[Collector]
    """Each domain's collector, in order."""
    grace_seconds: int = DEFAULT_GRACE_SECONDS
    """How long something stays after it became unused."""

    async def __call__(self, job: Job, progress: JobProgress, /) -> None:
        """Collect; raising fails the job.

        Args:
            job: The ``collect`` job.
            progress: Where the job reports, counting collectors.
        """
        errors: list[Exception] = []
        await progress.report(done=0, total=len(self.collectors))
        for done, collector in enumerate(self.collectors, 1):
            try:
                await collector.collect(grace_seconds=self.grace_seconds)
            except Exception as error:
                log.exception("collection for %s failed", job.library)
                errors.append(error)
            await progress.report(done=done, total=len(self.collectors))
        if errors:
            raise errors[0]


@dataclass(frozen=True, slots=True, kw_only=True)
class GetAutoSyncUseCase:
    """Implements ``ports.driving.GetAutoSync``."""

    sources: LibrarySources
    """Tells which libraries exist."""
    schedules: AutoSyncStore
    """Where schedules are kept."""
    access: AccessPolicy
    """Decides what the caller may do with the library."""

    async def __call__(self, query: GetAutoSyncQuery) -> AutoSyncOut:
        """Return the library's schedule; ``enabled`` false when it has none.

        Args:
            query: The library.

        Returns:
            The schedule.
        """
        await _require(self.access, query.library, Access.READ)
        library = query.library.lower()
        await self.sources.get(library)  # an unknown library is not found
        found = await self.schedules.get(library)
        return AutoSyncOut.disabled(library) if found is None else AutoSyncOut.from_model(found)


@dataclass(frozen=True, slots=True, kw_only=True)
class SetAutoSyncUseCase:
    """Implements ``ports.driving.SetAutoSync``."""

    sources: LibrarySources
    """Tells which libraries exist."""
    schedules: AutoSyncStore
    """Where schedules are kept."""
    switch: ScheduleSwitch
    """Turns the tick on."""
    access: AccessPolicy
    """Decides what the caller may do with the library."""

    async def __call__(self, command: SetAutoSyncCommand) -> AutoSyncOut:
        """Store the schedule; the library is due at once, so the next tick checks it.

        Args:
            command: The library and its schedule.

        Returns:
            The schedule as stored.
        """
        await _require(self.access, command.library, Access.ADMINISTER)
        library = command.library.lower()
        await self.sources.get(library)
        auto_sync = AutoSync(
            library=library,
            tag_pattern=command.tag_pattern,
            keep_last=command.keep_last,
            interval_minutes=command.interval_minutes,
            sync_branches=command.sync_branches,
            revision=uuid.uuid4().hex,
        )
        await self.schedules.save(auto_sync)
        await self.switch.turn(on=True)
        return AutoSyncOut.from_model(auto_sync)


@dataclass(frozen=True, slots=True, kw_only=True)
class DisableAutoSyncUseCase:
    """Implements ``ports.driving.DisableAutoSync``."""

    sources: LibrarySources
    """Tells which libraries exist."""
    schedules: AutoSyncStore
    """Where schedules are kept."""
    switch: ScheduleSwitch
    """Turns the tick off once no library has a schedule."""
    access: AccessPolicy
    """Decides what the caller may do with the library."""

    async def __call__(self, command: DisableAutoSyncCommand) -> AutoSyncOut:
        """Forget the schedule; every version stays. The last one off stops the tick.

        Args:
            command: The library.

        Returns:
            The schedule, now off.
        """
        await _require(self.access, command.library, Access.ADMINISTER)
        library = command.library.lower()
        await self.sources.get(library)
        await self.schedules.delete(library)
        await _switch_to_need(self.schedules, self.switch)
        return AutoSyncOut.disabled(library)


@dataclass(frozen=True, slots=True, kw_only=True)
class SwitchScheduleUseCase:
    """Implements ``ports.driving.SwitchSchedule``."""

    schedules: AutoSyncStore
    """Where schedules are kept."""
    switch: ScheduleSwitch
    """Turns the tick on or off."""

    async def __call__(self) -> None:
        """Tick only while some library has a schedule."""
        await _switch_to_need(self.schedules, self.switch)


async def _switch_to_need(schedules: AutoSyncStore, switch: ScheduleSwitch) -> None:
    """Turn the tick on while some library has a schedule, off otherwise.

    Args:
        schedules: Where schedules are kept.
        switch: Turns the tick on or off.
    """
    await switch.turn(on=bool(await schedules.list_all()))


@dataclass(frozen=True, slots=True, kw_only=True)
class _Tally:
    """What a tick did so far."""

    checked: list[str] = field(default_factory=list)
    """The libraries checked."""
    imports: list[str] = field(default_factory=list)
    """IDs of the ``auto`` imports queued."""
    removed: list[str] = field(default_factory=list)
    """The ``auto`` versions removed, ``/owner/repo/ref``."""

    def out(self) -> ScheduledChecks:
        """Map the tally to the boundary.

        Returns:
            What the tick did.
        """
        return ScheduledChecks(checked=self.checked, imports=self.imports, removed=self.removed)


@dataclass(frozen=True, slots=True, kw_only=True)
class RunScheduledChecksUseCase:
    """Implements ``ports.driving.RunScheduledChecks``: one tick of the schedule (SYNC-02).

    The clock decides which libraries are due (``AutoSync.is_due``), so the schedule's own tick
    only needs to be finer than the shortest interval. Each due library is checked in turn:
    with a tag pattern the remote is asked for its tags and ``plan_auto_imports`` says what to
    queue (``auto`` imports, oldest first) and which ``auto`` versions to remove (through
    ``RemoveVersion``, which waits for nothing: a version being imported is left for the next
    check); with ``sync_branches`` the library is then re-synced by ``SyncLibrary`` from the
    same refs (listed once), which records its failures on the versions' jobs as a sync by hand
    does. What a check could not do is its ``last_error``; the check is recorded when it ends
    (compare-and-set: not over a schedule saved meanwhile), so a library that fails is tried
    again only after its interval. A schedule of a removed library is dropped, and the tick
    paused when none is left (``ScheduleSwitch``).
    """

    schedules: AutoSyncStore
    """Where schedules are kept and checks recorded."""
    sources: LibrarySources
    """Where a library's repository and versions are read."""
    remote: GitRemote
    """Lists a repository's refs."""
    vault: CredentialVault
    """Where the library's credential is kept."""
    jobs: JobRepository
    """Where jobs are stored."""
    clock: Clock
    """Tells the time: which libraries are due."""
    enqueue_job: EnqueueJob
    """Queues the ``auto`` imports."""
    sync_library: SyncLibraryFromRefs
    """Re-syncs the branches, from the refs listed for the tags."""
    remove_version: RemoveVersion
    """Removes the ``auto`` versions that fell out of ``keep_last``."""
    switch: ScheduleSwitch
    """Turns the tick off once no library has a schedule."""
    _running: asyncio.Lock = field(default_factory=asyncio.Lock, repr=False)
    """Held while a tick runs."""

    async def __call__(self) -> ScheduledChecks:
        """Check every due library; a tick that meets one still running does nothing.

        Returns:
            The libraries checked, the imports queued and the versions removed.
        """
        tally = _Tally()
        if self._running.locked():
            return tally.out()
        async with self._running:
            now = self.clock.now()
            for auto_sync in await self.schedules.list_all():
                if auto_sync.is_due(now):
                    await self._check_one(auto_sync, tally)
        return tally.out()

    async def _check_one(self, auto_sync: AutoSync, tally: _Tally) -> None:
        """Check one library and record the check; a removed library's schedule is dropped.

        Args:
            auto_sync: The library's schedule.
            tally: What the tick did so far; added to.
        """
        library = auto_sync.library
        try:
            error = await self._check(auto_sync, tally)
        except NotFoundError:  # the library was removed: so is its schedule
            await self.schedules.delete(library)
            await _switch_to_need(self.schedules, self.switch)
            return
        except Exception as raised:
            log.exception("the scheduled check of %s failed", library)
            error = _describe(raised)
        tally.checked.append(library)
        # Recorded only if nobody saved (or turned off) the schedule while it was checked.
        await self.schedules.record_check(auto_sync, auto_sync.checked(self.clock.now(), error))

    async def _check(self, auto_sync: AutoSync, tally: _Tally) -> str | None:
        """Import new tags, remove old ``auto`` versions and re-sync branches, as configured.

        Args:
            auto_sync: The library's schedule.
            tally: What the tick did so far; added to.

        Returns:
            What the check could not do, or None.
        """
        library = auto_sync.library
        source = await self.sources.get(library)
        errors: list[str] = []
        refs: RemoteRefs | None = None
        if auto_sync.tag_pattern is not None:
            credential: Credential | None = None
            try:
                credential = await self.vault.load(library, source.url.credential_scope)
                refs = await self.remote.list_refs(source.url, credential=credential)
            except DomainError as raised:
                errors.append(f"tags not checked: {_anonymous(raised, credential)}")
            else:
                errors += await self._tags(auto_sync, ref_tips(refs), tally)
        if auto_sync.sync_branches:
            try:
                # The refs listed for the tags; without them (none, or the remote failed) the
                # sync asks itself, and records a failure on the versions' jobs.
                await self.sync_library(
                    SyncLibraryCommand(library=library), refs=refs, scheduled=True
                )
            except VersionImportingError:
                pass  # the branch is being imported already
            except DomainError as raised:  # also recorded on the versions' jobs
                errors.append(f"branches not synced: {raised}")
        return "; ".join(errors) or None

    async def _tags(
        self, auto_sync: AutoSync, tips: Sequence[ResolvedRef], tally: _Tally
    ) -> list[str]:
        """Queue the imports and the removals ``plan_auto_imports`` asks for.

        Args:
            auto_sync: The library's schedule.
            tips: The refs the remote advertises.
            tally: What the tick did so far; added to.

        Returns:
            What could not be queued or removed.
        """
        return await AutoImports(
            sources=self.sources,
            jobs=self.jobs,
            clock=self.clock,
            enqueue_job=self.enqueue_job,
            remove_version=self.remove_version,
        ).run(auto_sync, tips, tally)


@dataclass(frozen=True, slots=True, kw_only=True)
class AutoImports:
    """The tag part of a scheduled check, shared with the ``push`` job of a pushed tag."""

    sources: LibrarySources
    """Where a library's versions are read."""
    jobs: JobRepository
    """Where jobs are stored."""
    clock: Clock
    """Tells the time: how long a failed tag is held back."""
    enqueue_job: EnqueueJob
    """Queues the ``auto`` imports."""
    remove_version: RemoveVersion
    """Removes the ``auto`` versions that fell out of ``keep_last``."""

    async def run(
        self, auto_sync: AutoSync, tips: Sequence[ResolvedRef], tally: _Tally
    ) -> list[str]:
        """Queue the imports and the removals ``plan_auto_imports`` asks for.

        Args:
            auto_sync: The library's schedule.
            tips: The refs the remote advertises.
            tally: What was done so far; added to.

        Returns:
            What could not be queued or removed.
        """
        library = auto_sync.library
        versions = await self.sources.imported_versions(library)
        jobs = await self.jobs.list_for_library(library)  # newest first
        held = _failed_tags(
            jobs,
            versions,
            now=self.clock.now(),
            interval=timedelta(minutes=auto_sync.interval_minutes),
        )
        plan = plan_auto_imports(auto_sync, tips, versions, failed=held)
        busy = _busy_refs(jobs)
        errors: list[str] = []
        for tip in plan.imports:
            if tip.name in busy:
                continue
            try:
                job = await _enqueue_import(self.enqueue_job, library, tip, VersionOrigin.AUTO)
            except VersionImportingError:
                continue  # queued by someone else meanwhile
            except DomainError as raised:
                errors.append(f"{tip.name!r} not queued: {raised}")
            else:
                tally.imports.append(job.id)
        for ref in plan.removals:
            try:
                await self.remove_version(RemoveVersionCommand(library=library, ref=ref))
            except ImportInProgressError, NotFoundError:
                continue  # being imported (tried at the next check), or already gone
            except DomainError as raised:
                errors.append(f"{ref!r} not removed: {raised}")
            else:
                tally.removed.append(f"{library}/{ref}")
        return errors


def _failed_tags(
    jobs: Sequence[Job], versions: Sequence[ImportedRef], *, now: datetime, interval: timedelta
) -> set[tuple[str, str]]:
    """Return (ref, commit) of the refs that are no version and are not to be imported now.

    A failure the same commit would meet again (``PERMANENT_IMPORT_FAILURES``) holds the tag
    back until it moves, and so does an import a person cancelled (importing the tag by hand
    still works). An ``unexpected`` one (a bug, perhaps at that commit) backs off: after
    the n-th in a row at the same commit, the tag waits 2**(n-1) - 1 more check intervals, at
    most ``UNEXPECTED_BACKOFF_CAP``. Any other failure (an unreachable repository, a refused
    credential...) is tried at the next check.

    Args:
        jobs: The library's jobs, newest first.
        versions: The library's versions.
        now: The time of the check.
        interval: The library's check interval.

    Returns:
        The (tag, commit) pairs held back.
    """
    have = {v.ref for v in versions}
    imports: dict[str, list[Job]] = {}
    for job in jobs:  # newest first
        if job.version and job.kind in IMPORT_KINDS:
            imports.setdefault(job.version, []).append(job)
    held: set[tuple[str, str]] = set()
    for ref, tried in imports.items():
        last = tried[0]
        if ref in have or not last.commit_sha:
            continue
        if last.state is JobState.CANCELLED:  # a person stopped it: not again at this commit
            held.add((ref, last.commit_sha))
            continue
        if last.state is not JobState.FAILED:
            continue
        backing_off = (
            last.error_code == UNEXPECTED_ERROR
            and last.finished_at is not None
            and now < last.finished_at + _backoff(tried, interval)
        )
        if last.error_code in PERMANENT_IMPORT_FAILURES or backing_off:
            held.add((ref, last.commit_sha))
    return held


def _backoff(tried: Sequence[Job], interval: timedelta) -> timedelta:
    """How long after its last failure a tag that keeps failing ``unexpected`` waits.

    Args:
        tried: The tag's imports, newest first.
        interval: The library's check interval.

    Returns:
        The wait, doubling with each failure in a row, at most ``UNEXPECTED_BACKOFF_CAP``.
    """
    last = tried[0]
    in_a_row = 0
    for job in tried:  # newest first
        if (job.state, job.error_code, job.commit_sha) != (
            JobState.FAILED,
            UNEXPECTED_ERROR,
            last.commit_sha,
        ):
            break
        in_a_row += 1
    doublings = min(in_a_row - 1, _MAX_DOUBLINGS)
    return min(interval * (2**doublings - 1), UNEXPECTED_BACKOFF_CAP)


@dataclass(frozen=True, slots=True, kw_only=True)
class EmbeddingQueue:
    """Queues ``embed`` jobs for the versions the embedding model has not fully embedded.

    Only a *queued* job counts as one already: a running one may be embedding with a model
    that changed meanwhile, and stops without covering the version for the new one. A version
    whose newest ``embed`` job a person cancelled is left alone unless ``retry_cancelled``: the
    start and the nightly upkeep must not undo the cancellation, an import or a changed model
    (new chunks to embed, or a new space) queue it again.
    """

    jobs: JobRepository
    """Where jobs are stored."""
    runner: JobRunner
    """Told about each new job."""
    clock: Clock
    """Stamps new jobs."""
    embedder: VersionEmbedder
    """Names the versions not fully embedded."""

    async def __call__(
        self,
        library: str | None,
        *,
        besides: tuple[str, str] | None = None,
        retry_cancelled: bool = False,
    ) -> int:
        """Queue one ``embed`` job per version not fully embedded, unless one is queued already.

        Args:
            library: Only this library's versions; ``None``: every library's.
            besides: A (library, version) to leave out: the job that is embedding it.
            retry_cancelled: Also the versions whose newest ``embed`` job was cancelled.

        Returns:
            How many jobs were queued.
        """
        queued = 0
        waiting: dict[str, set[str | None]] = {}
        for version in await self.embedder.unembedded(library):
            if (version.library, version.ref) == besides:
                continue
            if version.library not in waiting:
                waiting[version.library] = await self._skipped(
                    version.library, retry_cancelled=retry_cancelled
                )
            if version.ref in waiting[version.library]:
                continue
            job = Job.queued(
                job_id=_new_job_id(),
                kind=EMBED_JOB,
                library=version.library,
                version=version.ref,
                now=self.clock.now(),
                origin=VersionOrigin.AUTO,  # the instance embeds on its own, nobody asks
            )
            await self.jobs.add(job)
            await self.runner.submit(job)
            waiting[version.library].add(version.ref)
            queued += 1
        return queued

    async def _skipped(self, library: str, *, retry_cancelled: bool) -> set[str | None]:
        """Return the library's versions not to queue: one waits, or a person cancelled it.

        Args:
            library: The library ID.
            retry_cancelled: Queue the cancelled ones again.

        Returns:
            Their refs.
        """
        skipped = {
            job.version
            for job in await self.jobs.list_unfinished_for_library(library)
            if job.kind == EMBED_JOB and job.state is JobState.QUEUED
        }
        if not retry_cancelled:
            skipped |= {
                job.version
                for job in await self.jobs.list_newest_of_kind(library, EMBED_JOB)
                if job.state is JobState.CANCELLED
            }
        return skipped


@dataclass(frozen=True, slots=True, kw_only=True)
class QueueEmbeddingUseCase:
    """Implements ``ports.driving.QueueEmbedding``."""

    queue: EmbeddingQueue | None = None
    """Queues the jobs; ``None`` when this process embeds nothing."""

    async def __call__(self, command: QueueEmbeddingCommand) -> QueuedEmbedding:
        """Queue the ``embed`` jobs the library (or every library) needs.

        Args:
            command: Which library.

        Returns:
            How many jobs were queued.
        """
        if self.queue is None:
            return QueuedEmbedding(queued=0)
        queued = await self.queue(command.library, retry_cancelled=command.retry_cancelled)
        return QueuedEmbedding(queued=queued)


@dataclass(frozen=True, slots=True, kw_only=True)
class EmbedAfterJob:
    """Implements ``ports.driven.JobHandler`` around a job that stores chunks: embeds them next.

    When the job succeeds, the library's versions that are not fully embedded get ``embed``
    jobs; they run after it (one job per library at a time). Failing to queue them never fails
    the job: the next start queues what is still missing.
    """

    inner: JobHandler
    """The job that stores chunks (an import, a re-processing)."""
    queue: EmbeddingQueue
    """Queues the ``embed`` jobs."""

    async def __call__(self, job: Job, progress: JobProgress, /) -> None:
        """Run the job, then queue the embedding of what it stored.

        Args:
            job: The job.
            progress: Where it reports.
        """
        await self.inner(job, progress)
        try:
            # What it stored is new: a version whose embedding was cancelled is queued again.
            await self.queue(job.library, retry_cancelled=True)
        except Exception:
            log.exception("could not queue the embedding of %s after job %s", job.library, job.id)


@dataclass(frozen=True, slots=True, kw_only=True)
class EmbedVersionUseCase:
    """Implements ``ports.driven.JobHandler`` for ``EMBED_JOB``: embeds one version (RET-01).

    Durable steps: the plan, then one per batch of chunks, then the switch of spaces. A job that
    resumes after a crash continues at its first unfinished batch; a batch done twice stores the
    same vectors again (keyed by chunk). A plan that created the space of a new model queues the
    other versions' jobs too, so every version is embedded again and no search mixes models.
    """

    embedder: VersionEmbedder
    """Retrieval: plans, embeds a batch, switches spaces."""
    queue: EmbeddingQueue
    """Queues the other versions when the model changed."""
    checkpoints: Checkpoints = field(default_factory=_NoCheckpoints)
    """Makes each step durable; without it an interrupted job starts over."""
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep
    """Waits between tries of a batch the model did not answer for now (tests: no wait)."""

    async def __call__(self, job: Job, progress: JobProgress, /) -> None:
        """Embed the job's version, batch by batch.

        Args:
            job: The ``embed`` job (its library and version).
            progress: Where it reports: ``done`` of ``total`` chunks.
        """
        if job.version is None:
            return
        steps, library, ref = self.checkpoints, job.library, job.version
        plan: EmbedPlan = await steps.step(
            "plan the embedding", partial(self.embedder.plan, library, ref)
        )
        if plan.space_id is None:
            return
        if plan.created:
            await steps.step(
                "queue the other versions",
                partial(self.queue, None, besides=(library, ref), retry_cancelled=True),
            )
        await progress.report(done=0, total=plan.missing)
        embedded, reused, number = 0, 0, 0
        while True:
            number += 1
            batch: EmbeddedBatch = await steps.step(
                f"embed batch {number}", partial(self._batch, library, ref, plan)
            )
            embedded += batch.embedded
            done = embedded + reused
            if batch.left is not None:
                # What the job did not embed and is not left was embedded by a job sharing
                # chunks with it: done all the same, and counted as reused (#431).
                done = max(embedded, plan.missing - batch.left)
                if done - embedded > reused:
                    reused = done - embedded
                    await progress.chunking(chunked=0, reused=reused)
            await progress.report(done=done, total=max(done, plan.missing))
            if batch.finished:
                break
        await steps.step("switch embedding spaces", partial(self.embedder.finish, plan))

    async def _batch(self, library: str, ref: str, plan: EmbedPlan) -> EmbeddedBatch:
        """Embed one batch, trying again with a growing wait while the model is unavailable.

        Inside the batch's step, so a try that succeeds is what the step records.

        Args:
            library: The library ID.
            ref: The version.
            plan: The job's plan.

        Returns:
            What the batch embedded. After ``EMBED_ATTEMPTS`` tries the last
            ``EmbeddingUnavailableError`` fails the job; the next start or import queues the
            version again.
        """
        for attempt in range(EMBED_ATTEMPTS - 1):
            try:
                return await self.embedder.embed_batch(library, ref, plan)
            except EmbeddingUnavailableError:
                await self.sleep(EMBED_RETRY_SECONDS * 2**attempt)
        return await self.embedder.embed_batch(library, ref, plan)


# ---------------------------------------------------------------- the sources file (TEAM-02)


def _declared_entry(index: int, entry: SourceLibrary) -> DeclaredLibrary:
    """Normalize one entry of a sources file the way the server stores its settings.

    Args:
        index: Its position in ``libraries``.
        entry: The entry.

    Returns:
        The declared library.

    Raises:
        InvalidSourcesError: A setting cannot be stored (the URL, a pattern, a tag, the chunking
            or the schedule).
    """
    named = entry.id or f"url of entry {index}"
    try:
        url = RepositoryUrl.parse(entry.url)
        library_id = (entry.id or url.library_id).lower()
        named = library_id
        selection = PathSelection.of(entry.include_paths or (), entry.exclude_paths or ())
        schedule = entry.auto_sync
        return DeclaredLibrary(
            library_id=library_id,
            url=url,
            refs=tuple(entry.refs),
            include=None if entry.include_paths is None else selection.include,
            exclude=None if entry.exclude_paths is None else selection.exclude,
            tag_rules=None
            if entry.tag_rules is None
            else TagRule.many([(r.pattern, r.tag) for r in entry.tag_rules]),
            chunking=_chunking_of(entry.chunking),
            title=entry.title,
            description=entry.description,
            manages_auto_sync=schedule is not None,
            auto_sync=AutoSync(library=library_id, **schedule.model_dump()) if schedule else None,
        )
    except ValidationError as exc:
        raise InvalidSourcesError(index, named, str(exc)) from None


@dataclass(frozen=True, slots=True, kw_only=True)
class SourcesReader:
    """Reads the instance a sources file is compared with, and computes the plan."""

    known: KnownLibraries
    """Lists the libraries."""
    sources: LibrarySources
    """Reads a library's repository, settings and versions."""
    jobs: JobRepository
    """Tells which imports are queued or running."""
    schedules: AutoSyncStore
    """Reads the libraries' scheduled checks."""

    async def plan(self, command: PlanSourcesCommand) -> SourcesPlan:
        """Normalize the file, read the instance and compare them.

        Args:
            command: The file and whether to prune.

        Returns:
            The plan.
        """
        declared = list(starmap(_declared_entry, enumerate(command.sources.libraries)))
        current = [
            found
            for known in await self.known.all()
            if (found := await self._current(known.library_id))
        ]
        return plan_sources(declared, current, prune=command.prune)

    async def _current(self, library: str) -> CurrentLibrary | None:
        """Read one library as a sources file can declare it.

        Args:
            library: The library ID.

        Returns:
            The library, or None when it was removed meanwhile.
        """
        try:
            source = await self.sources.get(library)
            versions = await self.sources.imported_versions(library)
        except NotFoundError:
            return None
        busy = _busy_refs(await self.jobs.list_unfinished_for_library(library))
        return CurrentLibrary(
            library_id=library.lower(),
            source=source,
            versions=tuple(versions),
            busy_refs=frozenset(busy),
            auto_sync=await self.schedules.get(library),
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class PlanSourcesUseCase:
    """Implements ``ports.driving.PlanSources``."""

    reader: SourcesReader
    """Computes the plan."""

    async def __call__(self, command: PlanSourcesCommand) -> SourcesPlanOut:
        """Compare the file with the instance; only reads.

        Args:
            command: The file and whether to prune.

        Returns:
            The plan.
        """
        return SourcesPlanOut.from_model(await self.reader.plan(command))


@dataclass(slots=True, kw_only=True)  # conventions: allow-mutable-dataclass -- filled step by step
class _Applying:
    """What apply has done so far for one library."""

    jobs: list[str] = field(default_factory=list)
    """The jobs queued."""
    wrote: bool = False
    """Whether a write succeeded: a later failure leaves the library changed, not ``failed``."""


@dataclass(frozen=True, slots=True, kw_only=True)
class ApplySourcesUseCase:
    """Implements ``ports.driving.ApplySources`` with ingestion's own driving ports."""

    reader: SourcesReader
    """Computes the plan."""
    add_library: AddLibrary
    """Creates a library and queues its first import."""
    add_version: AddVersion
    """Queues the import of another ref."""
    update_library_settings: UpdateLibrarySettings
    """Stores paths, tag rules and chunking, and queues the re-processing."""
    set_auto_sync: SetAutoSync
    """Turns a scheduled check on, or changes it."""
    disable_auto_sync: DisableAutoSync
    """Turns a scheduled check off."""
    remove_version: RemoveVersion
    """Removes an undeclared version (``prune``)."""
    remove_library: RemoveLibrary
    """Removes an undeclared library (``prune``)."""
    texts: LibraryTexts
    """Stores a declared title and description the way an edit by hand is stored."""

    async def __call__(self, command: ApplySourcesCommand) -> AppliedSources:
        """Plan again, then create, update and (only with ``prune``) remove, library by library.

        Within a library the steps stop at the first failure; the other libraries go on.
        Settings are written only when the plan shows a change, so a second apply calls no
        write port.

        Args:
            command: The file and whether to prune.

        Returns:
            The plan and the outcome per library.
        """
        plan = await self.reader.plan(command)
        results = [
            *[
                await self._step(d.library_id, "created", partial(self._create, d))
                for d in plan.create
            ],
            *[
                await self._step(u.library_id, "updated", partial(self._update, u))
                if u.writes
                else LibraryOutcome(library_id=u.library_id, action="unchanged", jobs=[])
                for u in plan.update
            ],
            *[LibraryOutcome(library_id=i, action="unchanged", jobs=[]) for i in plan.unchanged],
        ]
        if plan.prune:
            results += [
                await self._step(c.library_id, "removed", partial(self._remove, c.library_id))
                for c in plan.undeclared
            ]
        results += [
            LibraryOutcome(
                library_id=e.library_id,
                action="failed",
                jobs=[],
                error_code=e.code,
                error=e.message,
            )
            for e in plan.errors
        ]
        return AppliedSources(
            plan=SourcesPlanOut.from_model(plan),
            results=results,
            failed=sum(r.error is not None for r in results),
        )

    @staticmethod
    async def _step(
        library: str,
        action: Literal["created", "updated", "removed"],
        work: Callable[[_Applying], Awaitable[None]],
    ) -> LibraryOutcome:
        """Run one library's writes; a failure is reported, not raised.

        Args:
            library: The library ID.
            action: What success means.
            work: The writes.

        Returns:
            What was done, with the error if a step failed.
        """
        applying = _Applying()
        try:
            await work(applying)
        except Exception as exc:
            if isinstance(exc, DomainError):
                code, message = exc.code, str(exc)
            else:
                log.exception("applying the sources file to %s failed", library)
                code, message = UNEXPECTED_ERROR, "unexpected error; see the server log"
            return LibraryOutcome(
                library_id=library,
                action=action if applying.wrote else "failed",
                jobs=applying.jobs,
                error_code=code,
                error=message,
            )
        return LibraryOutcome(library_id=library, action=action, jobs=applying.jobs)

    async def _create(self, declared: DeclaredLibrary, applying: _Applying) -> None:
        """Add the library with its first ref, then its other refs, then its schedule.

        Args:
            declared: The declaration.
            applying: Collects the jobs.
        """
        first, *others = declared.refs
        added = await self.add_library(
            AddLibraryCommand(
                url=declared.url.url,
                library_id=declared.library_id,
                ref=first,
                include_paths=list(declared.include or ()),
                exclude_paths=list(declared.exclude or ()),
                tag_rules=[
                    TagRuleIn(pattern=r.pattern, tag=r.tag) for r in declared.tag_rules or ()
                ],
                chunking=None if declared.chunking is None else ChunkingIn.of(declared.chunking),
                context7_paths=not declared.manages_paths,
            )
        )
        applying.wrote = True
        applying.jobs.append(added.job_id)
        if declared.title is not None or declared.description is not None:
            await self.texts.save(
                added.library_id, title=declared.title, description=declared.description
            )
        await self._add_refs(added.library_id, others, applying)
        if declared.auto_sync is not None:
            await self._schedule(added.library_id, declared.auto_sync)

    async def _update(self, update: LibraryUpdate, applying: _Applying) -> None:
        """Store the changed settings, add the missing refs, set the schedule, prune versions.

        Settings the file does not manage are sent as stored: ``UpdateLibrarySettings`` takes
        paths and tag rules as a whole set.

        Args:
            update: The difference.
            applying: Collects the jobs.
        """
        library, declared = update.library_id, update.declared
        if update.text_changed:
            await self.texts.save(
                library,
                title=declared.title if SourcesField.TITLE in update.changed else None,
                description=declared.description
                if SourcesField.DESCRIPTION in update.changed
                else None,
            )
            applying.wrote = True
        if update.settings_changed:
            selection = update.selection
            stored = await self.update_library_settings(
                UpdateLibrarySettingsCommand(
                    library=library,
                    include_paths=list(selection.include),
                    exclude_paths=list(selection.exclude),
                    tag_rules=[TagRuleIn(pattern=r.pattern, tag=r.tag) for r in update.tag_rules],
                    chunking=None
                    if declared.chunking is None
                    else ChunkingIn.of(declared.chunking),
                )
            )
            applying.wrote = True
            if stored.job_id is not None:
                applying.jobs.append(stored.job_id)
        await self._add_refs(library, update.refs_to_add, applying)
        if update.auto_sync_changes:
            if declared.auto_sync is None:
                await self.disable_auto_sync(DisableAutoSyncCommand(library=library))
            else:
                await self._schedule(library, declared.auto_sync)
            applying.wrote = True
        if update.prune:
            for ref in update.undeclared_versions:
                removed = await self.remove_version(RemoveVersionCommand(library=library, ref=ref))
                applying.wrote = True
                if removed.collection_job_id is not None:
                    applying.jobs.append(removed.collection_job_id)

    async def _add_refs(self, library: str, refs: Sequence[str], applying: _Applying) -> None:
        """Queue the import of each ref.

        Args:
            library: The library ID.
            refs: The refs to add.
            applying: Collects the jobs.
        """
        for ref in refs:
            added = await self.add_version(AddVersionCommand(library=library, ref=ref))
            applying.wrote = True
            applying.jobs.append(added.job_id)

    async def _schedule(self, library: str, auto_sync: AutoSync) -> None:
        """Turn the library's scheduled check on with the declared settings.

        Args:
            library: The library ID.
            auto_sync: The declared schedule.
        """
        await self.set_auto_sync(
            SetAutoSyncCommand(
                library=library,
                tag_pattern=auto_sync.tag_pattern,
                keep_last=auto_sync.keep_last,
                interval_minutes=auto_sync.interval_minutes,
                sync_branches=auto_sync.sync_branches,
            )
        )

    async def _remove(self, library: str, applying: _Applying) -> None:
        """Remove an undeclared library (``prune``).

        Args:
            library: The library ID.
            applying: Collects the collection job.
        """
        removed = await self.remove_library(RemoveLibraryCommand(library=library))
        applying.wrote = True
        if removed.collection_job_id is not None:
            applying.jobs.append(removed.collection_job_id)


# ---------------------------------------------------------------- push webhooks (TEAM-03)


@dataclass(frozen=True, slots=True, kw_only=True)
class GetWebhookUseCase:
    """Implements ``ports.driving.GetWebhook``."""

    sources: LibrarySources
    """Tells which libraries exist."""
    webhooks: WebhookSecrets
    """Where webhook secrets are kept."""

    async def __call__(self, query: WebhookQuery) -> WebhookOut:
        """Say whether the library's webhook is on and since when; the secret is not opened.

        Args:
            query: The library.

        Returns:
            The webhook, without its secret.
        """
        library = query.library.lower()
        await self.sources.get(library)  # an unknown library is not found
        created_at = await self.webhooks.created_at(library)
        if created_at is None:
            return WebhookOut.disabled(library)
        return WebhookOut(library=library, enabled=True, created_at=created_at)


@dataclass(frozen=True, slots=True, kw_only=True)
class SetWebhookUseCase:
    """Implements ``ports.driving.SetWebhook``."""

    sources: LibrarySources
    """Tells which libraries exist."""
    webhooks: WebhookSecrets
    """Where webhook secrets are kept."""
    clock: Clock
    """Tells the time the secret was created."""

    async def __call__(self, query: WebhookQuery) -> WebhookCreated:
        """Make a new secret (``WEBHOOK_SECRET_BYTES`` random bytes, URL-safe) and store it.

        It replaces the library's previous secret at once: a delivery signed with that one is
        refused from now on.

        Args:
            query: The library.

        Returns:
            The webhook with its secret, shown this once.
        """
        library = query.library.lower()
        await self.sources.get(library)
        webhook = Webhook(
            library=library,
            secret=secrets.token_urlsafe(WEBHOOK_SECRET_BYTES),
            created_at=self.clock.now(),
        )
        await self.webhooks.save(webhook)
        return WebhookCreated.created(webhook)


@dataclass(frozen=True, slots=True, kw_only=True)
class DisableWebhookUseCase:
    """Implements ``ports.driving.DisableWebhook``."""

    sources: LibrarySources
    """Tells which libraries exist."""
    webhooks: WebhookSecrets
    """Where webhook secrets are kept."""

    async def __call__(self, query: WebhookQuery) -> WebhookOut:
        """Forget the secret: every delivery for the library is refused from now on.

        Args:
            query: The library.

        Returns:
            The webhook, now off.
        """
        library = query.library.lower()
        await self.sources.get(library)
        await self.webhooks.delete(library)
        return WebhookOut.disabled(library)


def _dummy_secret() -> str:
    """Make the key an unknown library's delivery is checked against, so it costs one HMAC.

    Returns:
        A random secret no library has.
    """
    return secrets.token_urlsafe(WEBHOOK_SECRET_BYTES)


@dataclass(frozen=True, slots=True, kw_only=True)
class ReceiveWebhookUseCase:
    """Implements ``ports.driving.ReceiveWebhook``.

    A refused delivery costs one indexed read and one HMAC and writes nothing: the secret is read
    by library (an unknown one has none, and is checked against a random key all the same), the
    signature is checked over the raw body, and only then is anything in it read. An accepted
    one costs a few reads and writes: its delivery ID is recorded (a redelivery is answered
    ``duplicate``), the pushed refs routed (``route_push``), and a ``push`` job queued for each,
    a second one of a ref that already waits joining it. No git work is done here.
    """

    webhooks: WebhookSecrets
    """Where the webhook secrets are kept."""
    deliveries: WebhookDeliveries
    """The deliveries accepted lately."""
    sources: LibrarySources
    """Where a library's versions are read."""
    schedules: AutoSyncStore
    """Where a library's tag pattern is read."""
    enqueue_job: EnqueueJob
    """Queues the ``push`` jobs."""
    clock: Clock
    """Tells the time a delivery is received."""
    _dummy: str = field(default_factory=_dummy_secret, repr=False)
    """Checked against when the library has no secret, so every refusal takes one HMAC."""

    async def __call__(self, command: ReceiveWebhookCommand) -> WebhookReceipt:
        """Verify the delivery, then remember it and queue what it asks for.

        Args:
            command: The library and the delivery as received.

        Returns:
            ``queued``, ``duplicate`` or ``ignored``.

        Raises:
            InvalidWebhookSignatureError: The delivery is not proven by the library's secret
                (or there is no such secret, forge or library).
        """
        library = command.library.lower()
        provider = webhook_provider(command.headers)
        try:
            webhook = await self.webhooks.get(library)
        except WebhookSecretUnreadableError:
            log.warning(
                "the webhook secret of %s cannot be read (the instance's secret key changed?): "
                "every delivery is refused until a new one is set",
                library,
            )
            webhook = None
        secret = self._dummy if webhook is None else webhook.secret
        signed = verify_webhook(
            provider or WebhookProvider.GITHUB, command.headers, command.body, secret
        )
        if webhook is None or provider is None or not signed:
            raise InvalidWebhookSignatureError
        event = parse_push(provider, command.headers, command.body)
        now = self.clock.now()
        delivery = WebhookDelivery(
            library=library, provider=provider, delivery_id=event.delivery_id, received_at=now
        )
        if not await self.deliveries.record(delivery, prune_before=now - WEBHOOK_DELIVERY_TTL):
            return WebhookReceipt(status="duplicate")
        try:
            return await self._queue(library, event)
        except BaseException:  # a cancellation too: the forge's retry is acted on
            await _forget_shielded(self.deliveries, delivery)
            raise

    async def _queue(self, library: str, event: PushEvent) -> WebhookReceipt:
        """Queue a ``push`` job for each pushed ref the library follows.

        Args:
            library: The library ID.
            event: The verified delivery.

        Returns:
            ``queued`` (a ref whose push already waits counts), or ``ignored``.
        """
        wanted = route_push(
            event,
            await self.sources.imported_versions(library),
            await self.schedules.get(library),
        )
        if not wanted:
            return WebhookReceipt(status="ignored")
        job_ids: list[str] = []
        for ref in wanted:
            try:
                job = await self.enqueue_job(
                    EnqueueJobCommand(
                        kind=PUSH_JOB,
                        library=library,
                        version=ref.name,
                        ref_kind=ref.kind,
                        origin=VersionOrigin.AUTO,
                    )
                )
            except PushQueuedError:
                continue  # a push of this ref already waits: it lists the remote when it runs
            job_ids.append(job.id)
        return WebhookReceipt(status="queued", job_ids=job_ids)


async def _forget_shielded(deliveries: WebhookDeliveries, delivery: WebhookDelivery) -> None:
    """Forget a delivery nothing was queued for; the cancellation that got here cannot stop it.

    Run as a task of its own and shielded, as ``_discard_shielded`` is. A failure is logged,
    never hides the cause.

    Args:
        deliveries: The deliveries accepted lately.
        delivery: The delivery to forget.
    """

    async def forget() -> None:
        """Forget, logging a failure instead of raising it."""
        try:
            await deliveries.forget(delivery)
        except Exception:
            log.exception("could not forget the webhook delivery %s", delivery.delivery_id)

    cleanup = asyncio.ensure_future(forget())
    _cleanups.add(cleanup)
    cleanup.add_done_callback(_cleanups.discard)
    await asyncio.shield(cleanup)


@dataclass(frozen=True, slots=True, kw_only=True)
class PushJobUseCase:
    """Implements ``ports.driven.JobHandler`` for ``PUSH_JOB``: what a pushed ref leads to.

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
            error = _anonymous(raised, credential)
            if error is raised:
                raise
            raise error from raised
        return await self.auto_imports.run(auto_sync, ref_tips(refs), _Tally())
