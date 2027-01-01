"""Add a version to a library."""

from contextlib import AsyncExitStack
from dataclasses import dataclass, replace

from exactdocs.ingestion.dtos import AddedVersion, AddVersionCommand
from exactdocs.ingestion.errors import (
    CommitImportedError,
    VersionExistsError,
    VersionImportingError,
)
from exactdocs.ingestion.models import Access, PathSelection, RefKind, resolve_ref
from exactdocs.ingestion.ports.driven import (
    AccessPolicy,
    CredentialVault,
    GitHubApp,
    GitRemote,
    JobRepository,
    LibraryLocks,
    LibrarySettingsStore,
    LibrarySources,
)
from exactdocs.ingestion.ports.driving import EnqueueJob
from exactdocs.ingestion.use_cases._access import require_role
from exactdocs.ingestion.use_cases._busy import busy_refs
from exactdocs.ingestion.use_cases._credentials import replacement_credential
from exactdocs.ingestion.use_cases._imports._enqueue import enqueue_import
from exactdocs.ingestion.use_cases._libraries._credentials import store_replacement
from exactdocs.ingestion.use_cases._libraries._settings._saving import saving_settings
from exactdocs_kernel import ValidationError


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
    github_app: GitHubApp
    """Reads repositories when the client chose the instance's GitHub App."""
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
        sent = await replacement_credential(
            command.credential, library, source.url, vault=self.vault, github_app=self.github_app
        )
        credential = sent or await self.vault.load(library, source.url.credential_scope)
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
            await store_replacement(  # The job reads it as soon as it starts.
                library,
                source.url,
                sent,
                vault=self.vault,
                access=self.access,
                sources=self.sources,
                locks=self.locks,
            )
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
