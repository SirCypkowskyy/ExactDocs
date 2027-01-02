"""Preview a repository's files and context7.json before it is added."""

from dataclasses import dataclass

from exactdocs.ingestion.constants import MAX_PREVIEW_FILES
from exactdocs.ingestion.dtos import PreviewRepositoryCommand, RepositoryPreview
from exactdocs.ingestion.models import PathSelection, RepositoryUrl, resolve_ref
from exactdocs.ingestion.ports.driven import (
    GitHubApp,
    GitRemote,
    RepositoryTree,
)
from exactdocs.ingestion.use_cases._credentials import checked_credential
from exactdocs.ingestion.use_cases._repositories._context7 import (
    context7_out,
    fetch_context7,
    prefilled,
)
from exactdocs.ingestion.use_cases._repositories._refs import full_refs


@dataclass(frozen=True, slots=True, kw_only=True)
class PreviewRepositoryUseCase:
    """Implements ``ports.driving.PreviewRepository``."""

    remote: GitRemote
    """Lists a repository's refs."""
    tree: RepositoryTree
    """Lists a commit's files and reads its ``context7.json``."""
    github_app: GitHubApp
    """Reads repositories when the client chose the instance's GitHub App."""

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
        credential = await checked_credential(command.credential, repository, self.github_app)
        selection = PathSelection.of(command.include_paths, command.exclude_paths)
        refs = await self.remote.list_refs(repository, credential=credential)
        resolved = resolve_ref(refs, command.ref)
        paths = await self.tree.list_files(
            repository,
            resolved.commit_sha,
            refs=full_refs(resolved.kind, resolved.name),
            credential=credential,
        )
        context7 = await fetch_context7(self.tree, repository, resolved, credential)
        selection = prefilled(selection, context7)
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
            context7=context7_out(context7),
            context7_warning=context7.warning,
        )
