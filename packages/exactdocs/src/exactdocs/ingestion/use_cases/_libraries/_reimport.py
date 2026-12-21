"""Re-import one version of a library."""

from dataclasses import dataclass

from exactdocs.ingestion.dtos import EnqueueJobCommand, ReimportedVersion, ReimportVersionCommand
from exactdocs.ingestion.errors import (
    NotATagError,
    RefDeletedError,
    TagNotMovedError,
    UnknownVersionError,
    VersionImportingError,
)
from exactdocs.ingestion.kinds import JobKind
from exactdocs.ingestion.models import Access, Credential, RefKind, ref_tips
from exactdocs.ingestion.ports.driven import (
    AccessPolicy,
    CredentialVault,
    GitRemote,
    JobRepository,
    LibrarySources,
)
from exactdocs.ingestion.ports.driving import EnqueueJob
from exactdocs.ingestion.use_cases._access import require_role
from exactdocs.ingestion.use_cases._busy import busy_refs
from exactdocs.ingestion.use_cases._failures import read_failure
from exactdocs_kernel import DomainError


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
