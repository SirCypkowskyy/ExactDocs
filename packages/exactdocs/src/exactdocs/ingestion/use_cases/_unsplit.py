"""Ingestion use cases. Each one satisfies a driving port structurally, without inheriting it.

The use cases not cut into topic modules yet, behind the package's re-exports (#885 cuts them).
"""

import asyncio
import logging
import uuid
import weakref
from collections.abc import (
    AsyncGenerator,
    Awaitable,
    Callable,
    Mapping,
    Sequence,
)
from contextlib import (
    AsyncExitStack,
    asynccontextmanager,
)
from dataclasses import dataclass, field, replace
from datetime import datetime
from functools import partial
from pathlib import Path
from typing import Literal

from exactdocs.ingestion.constants import (
    CHECKED_KINDS,
    CONTEXT7_FILE,
    CONTEXT7_MAX_BYTES,
    DEFAULT_IMPORT_BATCH_FILES,
    DEFAULT_MAX_ARTICLE_BYTES,
    DEFAULT_MAX_IMAGE_BYTES,
    DEFAULT_MAX_IMAGES_BYTES,
    DEFAULT_MAX_IMPORT_BYTES,
    INSTRUCTIONS_NOT_READ,
    KNOWN_BATCH,
    MAX_IMAGES,
    MAX_INSTRUCTION_FILE_BYTES,
    MAX_LISTED_REFS,
    MAX_LOGO_BYTES,
    MAX_PREVIEW_FILES,
    MAX_WANTED_IMAGES,
    OUTSIDE_IMAGES_BATCH,
    PARSER_VERSION,
    UNEXPECTED_ERROR,
)
from exactdocs.ingestion.constants._use_cases import _CASE_CLASH
from exactdocs.ingestion.dtos import (
    AddedLibrary,
    AddedVersion,
    AddLibraryCommand,
    AddVersionCommand,
    CheckedRepository,
    CheckRepositoryCommand,
    ChunkingIn,
    Context7Out,
    CredentialIn,
    EnqueueJobCommand,
    GetLibraryAccessQuery,
    LibraryAccess,
    ListRepositoryRefsQuery,
    PreviewRepositoryCommand,
    RefOut,
    ReimportedVersion,
    ReimportVersionCommand,
    RepositoryPreview,
    RepositoryRefs,
    SyncedLibrary,
    SyncedVersion,
    SyncLibraryCommand,
    TagRuleIn,
    UpdatedLibrarySettings,
    UpdateLibrarySettingsCommand,
)
from exactdocs.ingestion.errors import (
    CommitImportedError,
    FilesOverBudgetError,
    ImportNotPinnedError,
    ImportTooLargeError,
    InvalidContext7Error,
    LibraryCreationDeniedError,
    LibraryIdTakenError,
    NoArticlesError,
    NotATagError,
    PreviewBusyError,
    RefDeletedError,
    RepositoryAuthRequiredError,
    RepositoryTooLargeError,
    ReprocessFailedError,
    StoredTextOutdatedError,
    SyncFailedError,
    TagNotMovedError,
    UnknownLibraryError,
    UnknownVersionError,
    VersionExistsError,
    VersionImportingError,
)
from exactdocs.ingestion.kinds import CHANGE_JOBS, IMPORT_KINDS, JobKind
from exactdocs.ingestion.models import (
    Access,
    ArticleChunk,
    Context7Config,
    CopiedVersion,
    Credential,
    FetchedFile,
    FileProblem,
    GitRename,
    ImportedArticle,
    ImportedImage,
    ImportedInstruction,
    ImportedRef,
    ImportedVersion,
    ImportSource,
    InstructionPolicy,
    Job,
    JobId,
    JobState,
    NewLibrary,
    ParsedArticle,
    PathSelection,
    Person,
    ProblemCode,
    ProposedId,
    ReadmeSummary,
    RefKind,
    RemoteRefs,
    RepositoryUrl,
    ResolvedRef,
    SettingsChange,
    StoredArticleTags,
    SyncErrorCode,
    SyncStatus,
    TagRule,
    VersionOrigin,
    check_credential_fits,
    compose_renames,
    converted_article,
    converted_key,
    imported_tags,
    instruction_candidates,
    is_restructuredtext,
    is_unordered,
    logo_candidates,
    needs_conversion,
    parse_context7,
    pick_logo,
    previous_version,
    readme_summary,
    ref_tips,
    resolve_ref,
)
from exactdocs.ingestion.ports.driven import (
    AccessPolicy,
    Checkpoints,
    Chunker,
    ChunkIndex,
    CredentialVault,
    GitGateway,
    GitRemote,
    GuidancePolicy,
    ImportedTagStore,
    JobHandler,
    JobProgress,
    JobRepository,
    LibraryIds,
    LibraryLocks,
    LibraryLogos,
    LibrarySettingsStore,
    LibrarySources,
    MarkupConverter,
    NewLibraries,
    RenameSource,
    RepositoryFiles,
    RepositoryTree,
    Requester,
    StoredArticleSource,
    VersionCopier,
    VersionPublisher,
)
from exactdocs.ingestion.ports.driving import (
    EnqueueJob,
)
from exactdocs.ingestion.use_cases._access import require_role
from exactdocs.ingestion.use_cases._busy import busy_refs
from exactdocs.ingestion.use_cases._failures import describe_failure, failure_code, read_failure
from exactdocs.ingestion.use_cases._imports._articles import BatchArticle
from exactdocs.ingestion.use_cases._imports._batches import Batch
from exactdocs.ingestion.use_cases._imports._context7 import Context7Read
from exactdocs.ingestion.use_cases._imports._enqueue import enqueue_import
from exactdocs.ingestion.use_cases._imports._images import ImageBudget
from exactdocs.ingestion.use_cases._imports._instructions import Instructions
from exactdocs.ingestion.use_cases._imports._missing import MissingImage
from exactdocs.ingestion.use_cases._imports._parsing._articles import (
    cut_articles,
    parse_batch,
    shown_path,
)
from exactdocs.ingestion.use_cases._imports._reading._checkout import Checkout
from exactdocs.ingestion.use_cases._imports._reading._files import (
    instructions_of,
    load_file,
    read_plain,
)
from exactdocs.ingestion.use_cases._imports._reading._images import read_images
from exactdocs.ingestion.use_cases._imports._reading._included import CheckoutFiles
from exactdocs.ingestion.use_cases._imports._reading._selection import list_selected
from exactdocs.ingestion.use_cases._imports._skips import Skip
from exactdocs.ingestion.use_cases._jobs._execution._no_checkpoints import NoCheckpoints
from exactdocs.ingestion.use_cases._libraries._chunking import chunking_of
from exactdocs.ingestion.use_cases._nobody import nobody
from exactdocs.ingestion.use_cases._reprocessing._outcome import VersionOutcome
from exactdocs.ingestion.use_cases._shielded import (
    discard_pending,
    discard_shielded,
)
from exactdocs_kernel import (
    Clock,
    DomainError,
    ValidationError,
)

log = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, kw_only=True)
class _Stamp:
    """Who the jobs of one request are queued by."""

    origin: VersionOrigin
    """``auto`` when the instance asks on its own."""
    created_by: Person | None
    """The person whose request it is; ``None`` for the instance."""


def checked_credential(sent: CredentialIn | None, repository: RepositoryUrl) -> Credential | None:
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
        await require_role(self.access, query.library, Access.READ)
        library = query.library.lower()
        if not await self.library_ids.is_taken(ProposedId(library)):
            raise UnknownLibraryError(query.library)
        return LibraryAccess(private=await self.vault.has(library))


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
        credential = checked_credential(command.credential, repository)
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
        credential = checked_credential(query.credential, repository)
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
        credential = checked_credential(command.credential, repository)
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


def _prefilled(selection: PathSelection, context7: Context7Read) -> PathSelection:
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


def _context7_out(context7: Context7Read) -> Context7Out | None:
    """Map a usable ``context7.json`` to the boundary.

    Args:
        context7: What reading it gave.

    Returns:
        The file's settings, or None when there is none or it is ignored.
    """
    return None if context7.config is None else Context7Out.from_model(context7.config)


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
        credential = checked_credential(command.credential, repository)
        selection = PathSelection.of(command.include_paths, command.exclude_paths)
        tag_rules = TagRule.many([(r.pattern, r.tag) for r in command.tag_rules])
        chunking = chunking_of(command.chunking)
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
            job = await enqueue_import(self.enqueue_job, created, resolved)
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
    settings: LibrarySettingsStore
    """Stores the paths a first import will read."""
    locks: LibraryLocks
    """Shared with ordinary settings edits through enqueue and rollback."""

    async def __call__(self, command: AddVersionCommand) -> AddedVersion:
        """Pin once and enqueue. The job reads settings when it runs.

        Refuse imported refs, duplicate raw commits and busy refs (checked again on enqueue).
        Tags and branches at one commit stay distinct because the branch can move.

        Args:
            command: The library, ref and optional credential or replacement include paths.

        Returns:
            The pinned version and its queued import.

        Raises:
            ValidationError: Invalid paths, or a request to edit paths after a first import.
            VersionExistsError: The library has a version of that ref.
            CommitImportedError: The commit is already a version under another ref.
            VersionImportingError: An import of the ref is queued or running.
        """
        library = command.library
        await require_role(self.access, library, Access.CONTRIBUTE)
        source = await self.sources.get(library)
        if command.include_paths is not None:
            await require_role(self.access, library, Access.ADMINISTER)
            PathSelection.of(command.include_paths, source.selection.exclude)
        existing = {v.ref: v for v in await self.sources.imported_versions(library)}
        sent = checked_credential(command.credential, source.url)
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
        if resolved.name in busy_refs(await self.jobs.list_unfinished_for_library(library)):
            raise VersionImportingError(library, resolved.name)
        if sent is not None:
            await self.access.set_private(library, private=True)
            await self.vault.save(library, scope, sent)  # The job reads it as soon as it starts.
        async with AsyncExitStack() as edits:
            if command.include_paths is not None:
                await edits.enter_async_context(self.locks.of(library))
                if await self.sources.imported_versions(library):
                    message = "change the paths of a library with imported versions in the web UI"
                    raise ValidationError(message)
                current = await self.sources.get(library)
                selection = PathSelection.of(command.include_paths, current.selection.exclude)
                await edits.enter_async_context(
                    saving_settings(
                        self.settings, library, current, replace(current, selection=selection)
                    )
                )
            job = await enqueue_import(self.enqueue_job, library, resolved)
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
        busy = busy_refs(jobs)
        newest: dict[str, Job] = {}
        for job in jobs:
            # A `push` job names its ref too, but says nothing about how the version fared.
            if job.version and job.kind != JobKind.PUSH:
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
                        await self._failed(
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
                    kind=JobKind.REFRESH,  # fails, not resurrects, if the version was removed since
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
            kind=JobKind.REFRESH,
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
            read_failure: The remote could not be read: the error raised, or
                ``NotAGitRepositoryError`` for a login demand without a credential.
            RefDeletedError: The tag is gone upstream.
            TagNotMovedError: The tag still names the commit the version serves.
        """
        await require_role(self.access, command.library, Access.CONTRIBUTE)
        library = command.library
        source = await self.sources.get(library)  # an unknown library is not found
        versions = {v.ref: v for v in await self.sources.imported_versions(library)}
        current = versions.get(command.ref)
        if current is None:
            raise UnknownVersionError(library, command.ref)
        if current.kind is not RefKind.TAG:
            raise NotATagError(current.ref, current.kind)
        if current.ref in busy_refs(await self.jobs.list_unfinished_for_library(library)):
            raise VersionImportingError(library, current.ref)
        credential: Credential | None = None
        try:
            credential = await self.vault.load(library, source.url.credential_scope)
            refs = await self.remote.list_refs(source.url, credential=credential)
        except DomainError as raised:
            raise read_failure(raised, credential) from raised
        tips = {(t.kind, t.name): t.commit_sha for t in ref_tips(refs)}
        tip = tips.get((RefKind.TAG, current.ref))
        if tip is None:
            raise RefDeletedError(current.ref)
        if tip == current.commit_sha:
            raise TagNotMovedError(library, current.ref, tip)
        # The busy check is repeated, atomically, by ``enqueue_job`` (the repository).
        job = await self.enqueue_job(
            EnqueueJobCommand(
                kind=JobKind.REFRESH,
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


@asynccontextmanager
async def saving_settings(
    store: LibrarySettingsStore, library: str, old: ImportSource, new: ImportSource
) -> AsyncGenerator[SettingsChange | None]:
    """Save under the caller's lock and restore on failed or cancelled enqueue.

    Args:
        store: The library's settings writer.
        library: Library ID.
        old: The locked snapshot.
        new: The settings the job will read.

    Yields:
        The widest change, or None for unchanged settings.
    """
    if old.selection != new.selection:
        change = SettingsChange.PATHS
    elif old.chunking != new.chunking:
        change = SettingsChange.CHUNKING
    elif old.tag_rules != new.tag_rules:
        change = SettingsChange.TAGS
    else:
        yield None
        return
    await store.save(library, new.selection, new.tag_rules, new.chunking)
    try:
        yield change
    except BaseException:
        try:
            await store.save(library, old.selection, old.tag_rules, old.chunking)
        except Exception:
            log.exception("could not restore the settings of %s", library)
        raise


def job_changes() -> dict[JobKind, SettingsChange]:
    """The settings change each re-processing job applies.

    Returns:
        ``CHANGE_JOBS`` the other way round.
    """
    return {kind: SettingsChange(change) for change, kind in CHANGE_JOBS.items()}


def unhealed(jobs: Sequence[Job]) -> SettingsChange | None:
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
        change = job_changes().get(job.kind)
        if change is None:
            continue
        if job.state in {JobState.FAILED, JobState.CANCELLED}:
            if change.reach > covered and (worst is None or change.reach > worst.reach):
                worst = change
        else:
            covered = max(covered, change.reach)
    return worst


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
        (``unhealed``), so a retry with the same body re-runs it; else nothing. A smaller edit
        while a wider re-processing is unhealed queues the wider one: a ``retag`` would not
        re-import the version that failed, and would hide the failure.
        Edits of one library take turns (``locks``): read, compare, store, queue and roll back
        are one step against another edit (one process serves the API).

        Args:
            command: The library and its new settings.

        Returns:
            The settings as stored, the change, the job and the versions it re-processes.
        """
        await require_role(self.access, command.library, Access.ADMINISTER)
        library = command.library.lower()
        selection = PathSelection.of(command.include_paths, command.exclude_paths)
        tag_rules = TagRule.many([(r.pattern, r.tag) for r in command.tag_rules])
        sent = chunking_of(command.chunking)
        async with self.locks.of(library):
            current = await self.sources.get(library)
            chunking = current.chunking if sent is None else sent
            updated = replace(
                current, selection=selection, tag_rules=tuple(tag_rules), chunking=chunking
            )
            async with saving_settings(self.settings, library, current, updated) as edit:
                if edit is None:
                    change, refs, job_id = await self._retry(library)
                else:
                    refs = [v.ref for v in await self.sources.imported_versions(library)]
                    jobs = await self.jobs.list_for_library(library)
                    failed = unhealed(jobs)
                    change = failed if failed and failed.reach > edit.reach else edit
                    job_id = await self._queue(library, change) if refs or busy_refs(jobs) else None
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

    async def _retry(self, library: str) -> tuple[SettingsChange | None, list[str], str | None]:
        """Queue the library's widest failed re-processing not redone since; else do nothing.

        Args:
            library: The library ID.

        Returns:
            The change, the versions' refs and the job's ID; ``None``, ``[]``, ``None`` when
            nothing failed.
        """
        change = unhealed(await self.jobs.list_for_library(library))  # newest first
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
        reusable = {kind for kind, done in job_changes().items() if done.reach >= change.reach}
        for job in await self.jobs.list_unfinished_for_library(library):  # newest first
            if job.kind in reusable and job.state is JobState.QUEUED:
                return job.id
        queued = await self.enqueue_job(
            EnqueueJobCommand(kind=CHANGE_JOBS[change], library=library)
        )
        return queued.id


@dataclass(slots=True, kw_only=True)  # conventions: allow-mutable-dataclass -- step counters
class OneVersion:
    """Implements ``ports.driven.JobProgress`` for one version's re-import, inside its step.

    The job counts versions, not files (as ``retag`` does), so a file report is not passed on.
    Chunk and parse counters go on from the versions before, live. Problems are kept for the step's
    result and reported after it, so a resumed job reports them again from the result.
    """

    progress: JobProgress
    """The job's progress."""
    ref: str
    """The version being re-imported."""
    before: VersionOutcome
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

    def outcome(self, failure: tuple[str, str] | None = None) -> VersionOutcome:
        """Make the step's result.

        Args:
            failure: ``(code, reason)`` when the version failed.

        Returns:
            The version's counters, problems and failure.
        """
        return VersionOutcome(
            chunked=self.chunked,
            reused=self.reused,
            parsed=self.parsed,
            taken=self.taken,
            problems=tuple(self.problems),
            failure=failure,
        )


async def library_versions(sources: LibrarySources, library: str) -> tuple[ImportedRef, ...]:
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
    """Implements ``ports.driven.JobHandler`` for ``JobKind.REPROCESS``.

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
    checkpoints: Checkpoints = field(default_factory=NoCheckpoints)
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
        versions = await step(
            "list the versions", partial(library_versions, self.sources, job.library)
        )
        await progress.report(done=0, total=len(versions))
        total = VersionOutcome()
        failures: list[tuple[str, str, str]] = []
        for done, current in enumerate(versions, 1):
            tracker = OneVersion(progress=progress, ref=current.ref, before=total)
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

    async def _one(self, job: Job, current: ImportedRef, tracker: OneVersion) -> VersionOutcome:
        """Re-import one version, inside its durable step.

        Args:
            job: The ``reprocess`` job.
            current: The version.
            tracker: The version's progress.

        Returns:
            The version's outcome.
        """
        return await reimport(self.importer, job, current, tracker)


async def reimport(
    importer: JobHandler, job: Job, current: ImportedRef, tracker: OneVersion
) -> VersionOutcome:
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
        kind=JobKind.REFRESH,
        version=current.ref,
        commit_sha=current.commit_sha,  # where it is, never where its branch is now
        ref_kind=current.kind,
    )
    try:
        await importer(one, tracker)
    except Exception as error:
        log.warning("re-processing %s %s failed", job.library, current.ref, exc_info=True)
        return tracker.outcome((failure_code(error), describe_failure(error)))
    return tracker.outcome()


@dataclass(frozen=True, slots=True, kw_only=True)
class RetagLibraryUseCase:
    """Implements ``ports.driven.JobHandler`` for ``JobKind.RETAG``: nothing is fetched or chunked.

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
    checkpoints: Checkpoints = field(default_factory=NoCheckpoints)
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
        versions = await step(
            "list the versions", partial(library_versions, self.sources, job.library)
        )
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

    async def _one(self, library: str, ref: str) -> VersionOutcome:
        """Re-tag one version, inside its durable step; a failure is the outcome.

        Args:
            library: The library ID.
            ref: The version's ref.

        Returns:
            The version's outcome.
        """
        try:
            return VersionOutcome(reused=await self._retag(library, ref))
        except Exception as error:
            log.warning("re-tagging %s %s failed", library, ref, exc_info=True)
            return VersionOutcome(failure=(failure_code(error), describe_failure(error)))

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
    """Implements ``ports.driven.JobHandler`` for ``JobKind.RECHUNK``: nothing is fetched.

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
    checkpoints: Checkpoints = field(default_factory=NoCheckpoints)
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
        versions = await step(
            "list the versions", partial(library_versions, self.sources, job.library)
        )
        await progress.report(done=0, total=len(versions))
        total = VersionOutcome()
        failures: list[tuple[str, str, str]] = []
        for done, current in enumerate(versions, 1):
            tracker = OneVersion(progress=progress, ref=current.ref, before=total)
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

    async def _one(self, job: Job, current: ImportedRef, tracker: OneVersion) -> VersionOutcome:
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
            return await reimport(self.importer, job, current, tracker)
        except Exception as error:
            log.warning("re-chunking %s %s failed", job.library, current.ref, exc_info=True)
            return tracker.outcome((failure_code(error), describe_failure(error)))
        if copied is None:  # removed since the versions were listed: nothing to serve
            return tracker.outcome()
        try:
            published = await self._publish(
                job.library, current.ref, copied, source, chunker, tracker
            )
        except Exception as error:
            await discard_shielded(self.versions, self.index, job.library, copied.manifest_id)
            log.warning("re-chunking %s %s failed", job.library, current.ref, exc_info=True)
            return tracker.outcome((failure_code(error), describe_failure(error)))
        except BaseException:
            await discard_shielded(self.versions, self.index, job.library, copied.manifest_id)
            raise
        if not published:
            await discard_shielded(self.versions, self.index, job.library, copied.manifest_id)
            return await reimport(self.importer, job, current, tracker)
        return tracker.outcome()

    async def _publish(
        self,
        library: str,
        ref: str,
        copied: CopiedVersion,
        source: ImportSource,
        chunker: Chunker,
        tracker: OneVersion,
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
        cut, failed = await asyncio.to_thread(cut_articles, chunker, unknown)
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
        await activate(self.versions, self.index, self.tag_locks, library, copied.manifest_id)
        return True


@dataclass(frozen=True, slots=True, kw_only=True)
class ImportVersionUseCase:
    """Implements ``ports.driven.JobHandler`` for ``JobKind.IMPORT``: a whole version or nothing.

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
    checkpoints: Checkpoints = field(default_factory=NoCheckpoints)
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
            read_failure: The repository wanted a login: ``NotAGitRepositoryError`` when no
                credential was sent, else ``RepositoryAuthRequiredError``.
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
                checkout = Checkout(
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
                    "list the selected files", lambda: list_selected(self.gateway, checkout, source)
                )
                articles, wanted = await self._articles(
                    checkout, job.library, job.version, paths, source, chunker, progress
                )
                readme, context7, taken = await step(
                    "read the README, context7.json and the images",
                    lambda: self._assets(checkout, wanted),
                )
        except RepositoryAuthRequiredError as error:
            raise read_failure(error, credential) from error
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
        self, library: str, ref: str, readme: ReadmeSummary, context7: Context7Read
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
            await activate(self.versions, self.index, self.tag_locks, version.library, manifest_id)
        except BaseException:
            await discard_shielded(self.versions, self.index, version.library, manifest_id)
            raise

    async def _assets(
        self, checkout: Checkout, wanted: Sequence[str]
    ) -> tuple[ReadmeSummary, Context7Read, ImageBudget]:
        """Read the root README and ``context7.json``, and the wanted images the checkout holds.

        Args:
            checkout: The commit's checkout.
            wanted: The image paths the articles reference.

        Returns:
            The README's summary, ``context7.json``, and the images read with the budget.
        """
        folder = await checkout.folder()
        readme, context7 = await asyncio.to_thread(_root_files, folder, self.max_article_bytes)
        taken = ImageBudget(per_image=self.max_image_bytes, total=self.max_images_bytes)
        taken.absent = await asyncio.to_thread(read_images, folder, wanted, taken)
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
        taken: ImageBudget,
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
        for skip in (
            *taken.skipped,
            *outside.skipped,
            *(MissingImage(path=p) for p in outside.absent),
        ):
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
    ) -> Instructions:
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
            return Instructions()
        if await self.guidance.instruction_policy(job.library) is not InstructionPolicy.KEEP:
            return Instructions()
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
            return Instructions(failure=f"{INSTRUCTIONS_NOT_READ} ({type(error).__name__})")
        except Exception:  # never a reason to fail an import
            log.exception("no instruction files for %s", job.library)
            return Instructions(failure=INSTRUCTIONS_NOT_READ)
        return instructions_of(wanted, found)

    async def _outside_images(
        self,
        job: Job,
        source: ImportSource,
        credential: Credential | None,
        taken: ImageBudget,
    ) -> ImageBudget:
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
        outside = ImageBudget(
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
                    outside.absent += await asyncio.to_thread(read_images, folder, batch, outside)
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
        checkout: Checkout,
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
        articles: list[BatchArticle] = []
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

    async def _batch(self, checkout: Checkout, given: _BatchInput, progress: JobProgress) -> Batch:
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
        loaded, problems = parse_batch(given.paths, read, found)
        known = given.known
        asked = [sha for sha in dict.fromkeys(sha for _, sha, _ in loaded) if sha not in known]
        chunked: dict[str, tuple[ArticleChunk, ...]] = {}
        for start in range(0, len(asked), KNOWN_BATCH):
            chunked |= await self.index.known(given.config_hash, asked[start : start + KNOWN_BATCH])
        unknown: dict[str, ParsedArticle] = {}
        for _, blob_sha, parsed in loaded:
            if blob_sha not in known and blob_sha not in chunked:
                unknown.setdefault(blob_sha, parsed)
        cut, failed = await asyncio.to_thread(cut_articles, given.chunker, unknown)
        problems.extend(  # every path of a blob the chunker failed on is left out
            (shown_path(path), ProblemCode.UNPARSABLE, failed[sha])
            for path, sha, _ in loaded
            if sha in failed
        )
        loaded = [file for file in loaded if file[1] not in failed]
        every = {**known, **chunked, **cut}
        tags = {
            path: imported_tags(path, parsed.tags, given.source.tag_rules)
            for path, _, parsed in loaded
        }
        return Batch(
            articles=tuple(
                BatchArticle(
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
                result = await asyncio.to_thread(load_file, folder, path, self.max_article_bytes)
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
            files = CheckoutFiles(folder=folder, limit=self.max_article_bytes)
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


async def activate(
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
class DiscardInterruptedImportUseCase:
    """Implements ``ports.driven.RecoveryHook`` for ``JobKind.IMPORT``."""

    versions: VersionPublisher
    """Discards the pending manifests."""
    index: ChunkIndex
    """Discards the pending chunks."""

    async def __call__(self, job: Job, /) -> None:
        """Drop what the interrupted run stored; a library has one running import at a time.

        Args:
            job: The interrupted import.
        """
        await discard_pending(self.versions, self.index, job.library, None)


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
            data = read_plain(folder / name, limit)
            return ReadmeSummary() if isinstance(data, Skip) else readme_summary(data.decode())
        except FileNotFoundError:
            continue
        except Exception:
            log.exception("could not summarize the README of a checkout")
            return ReadmeSummary()
    return ReadmeSummary()


def _root_files(folder: Path, limit: int) -> tuple[ReadmeSummary, Context7Read]:
    """Read the root README and ``context7.json`` of a checkout; never raises.

    Args:
        folder: The checkout's folder.
        limit: The most bytes the README may have.

    Returns:
        The README's summary and what reading ``context7.json`` gave.
    """
    return _readme(folder, limit), _context7(folder)


def _context7(folder: Path) -> Context7Read:
    """Read and parse the root ``context7.json``; nothing if there is none. Never raises.

    Like the README it is read whatever the selection says and is untrusted. A file that is
    not a plain file, too big or not a valid ``context7.json`` gives a warning and is ignored.

    Args:
        folder: The checkout's folder.

    Returns:
        The parsed file, or why it is ignored.
    """
    try:
        data = read_plain(folder / CONTEXT7_FILE, CONTEXT7_MAX_BYTES)
        if isinstance(data, Skip):
            return Context7Read(warning=str(InvalidContext7Error(data.reason)))
        return Context7Read(config=parse_context7(data))
    except FileNotFoundError:
        return Context7Read()
    except InvalidContext7Error as error:
        return Context7Read(warning=str(error))
    except Exception:
        log.exception("could not read the context7.json of a checkout")
        return Context7Read(warning=str(InvalidContext7Error("it could not be read")))


async def _fetch_context7(
    tree: RepositoryTree | None,
    repository: RepositoryUrl,
    resolved: ResolvedRef,
    credential: Credential | None,
    *,
    busy_raises: bool = False,
) -> Context7Read:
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
        return Context7Read()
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
    return Context7Read(warning=str(InvalidContext7Error(reason)))


def _context7_of(found: FetchedFile) -> Context7Read:
    """Parse a fetched ``context7.json``.

    Args:
        found: What the tree read.

    Returns:
        The parsed file, or why it is ignored; nothing when the commit has none.
    """
    if found.problem is not None:
        return Context7Read(warning=str(InvalidContext7Error(found.problem)))
    if found.data is None:
        return Context7Read()
    try:
        return Context7Read(config=parse_context7(found.data))
    except InvalidContext7Error as error:
        return Context7Read(warning=str(error))


def _markup_name(path: str) -> Literal["reStructuredText", "AsciiDoc"]:
    """Name an article's markup in words for users.

    Args:
        path: The article's repository path.

    Returns:
        ``reStructuredText`` or ``AsciiDoc``.
    """
    return "reStructuredText" if is_restructuredtext(path) else "AsciiDoc"


# ---------------------------------------------------------------- the sources file (TEAM-02)


# ---------------------------------------------------------------- push webhooks (TEAM-03)
