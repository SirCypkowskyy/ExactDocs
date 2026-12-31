"""Add a library and queue the import of its first version."""

import logging
from dataclasses import dataclass

from exactdocs.ingestion.dtos import AddedLibrary, AddLibraryCommand
from exactdocs.ingestion.errors import LibraryCreationDeniedError, LibraryIdTakenError
from exactdocs.ingestion.models import (
    NewLibrary,
    PathSelection,
    ProposedId,
    RepositoryUrl,
    TagRule,
    resolve_ref,
)
from exactdocs.ingestion.ports.driven import (
    AccessPolicy,
    CredentialVault,
    GitHubApp,
    GitRemote,
    LibraryIds,
    NewLibraries,
    RepositoryTree,
)
from exactdocs.ingestion.ports.driving import EnqueueJob
from exactdocs.ingestion.use_cases._credentials import checked_credential
from exactdocs.ingestion.use_cases._imports._enqueue import enqueue_import
from exactdocs.ingestion.use_cases._libraries._chunking import chunking_of
from exactdocs.ingestion.use_cases._libraries._credentials import store_credential
from exactdocs.ingestion.use_cases._repositories._context7 import (
    context7_out,
    fetch_context7,
    prefilled,
)

log = logging.getLogger(__name__)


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
    github_app: GitHubApp
    """Reads repositories when the client chose the instance's GitHub App."""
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
        credential = await checked_credential(command.credential, repository, self.github_app)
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
        context7 = await fetch_context7(
            self.tree, repository, resolved, credential, busy_raises=prefill
        )
        if prefill:
            selection = prefilled(selection, context7)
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
            await store_credential(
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
                "context7": context7_out(context7),
                "context7_warning": context7.warning,
            }
        )
