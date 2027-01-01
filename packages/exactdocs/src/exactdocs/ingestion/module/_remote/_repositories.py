"""Reading a repository: checking it, its refs, a preview, and the credential it is read with."""

from dataclasses import dataclass
from typing import Self

from exactdocs.ingestion.module._absent._fallbacks import Fallbacks
from exactdocs.ingestion.module._absent._stores._no_tree import NoTree
from exactdocs.ingestion.ports.driven import AccessPolicy, GitRemote, LibraryIds, RepositoryTree
from exactdocs.ingestion.ports.driving import (
    CheckRepository,
    GetLibraryInstallationPage,
    ListRepositoryRefs,
    PreviewRepository,
    ReplaceCredential,
)
from exactdocs.ingestion.use_cases import (
    CheckRepositoryUseCase,
    GetLibraryInstallationPageUseCase,
    ListRepositoryRefsUseCase,
    PreviewRepositoryUseCase,
    ReplaceCredentialUseCase,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class Repositories:
    """The ports that look at a repository, and the one that changes how it is read."""

    check_repository: CheckRepository
    """Validates a git URL and proposes a library ID, saving nothing."""
    get_library_installation_page: GetLibraryInstallationPage
    """Finds where on GitHub the app that reads a library is installed."""
    list_repository_refs: ListRepositoryRefs
    """Lists a repository's branches and tags."""
    preview_repository: PreviewRepository
    """Lists the files an import would take, importing nothing."""
    replace_credential: ReplaceCredential
    """Reads a library's repository with another credential from now on."""

    @classmethod
    def build(
        cls,
        *,
        remote: GitRemote,
        library_ids: LibraryIds,
        tree: RepositoryTree | None,
        fallbacks: Fallbacks,
        access: AccessPolicy,
    ) -> Self:
        """Build the ports over the remote.

        Args:
            remote: Lists a repository's refs.
            library_ids: Tells which library IDs are taken.
            tree: Lists files; None disables previews.
            fallbacks: The shared adapters: sources, credentials and the GitHub App.
            access: Library roles.

        Returns:
            The ports.
        """
        github_app = fallbacks.github_app
        return cls(
            check_repository=CheckRepositoryUseCase(
                remote=remote, library_ids=library_ids, github_app=github_app
            ),
            get_library_installation_page=GetLibraryInstallationPageUseCase(
                github_app=github_app,
                sources=fallbacks.sources,
                vault=fallbacks.vault,
                access=access,
            ),
            list_repository_refs=ListRepositoryRefsUseCase(
                remote=remote, github_app=github_app, vault=fallbacks.vault
            ),
            preview_repository=PreviewRepositoryUseCase(
                remote=remote, tree=tree or NoTree(), github_app=github_app
            ),
            replace_credential=ReplaceCredentialUseCase(
                remote=remote,
                sources=fallbacks.sources,
                vault=fallbacks.vault,
                github_app=github_app,
                access=access,
                locks=fallbacks.library_locks,
            ),
        )
