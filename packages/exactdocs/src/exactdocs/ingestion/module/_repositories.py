"""Looking at a repository before it is a library: checking it, its refs, a preview."""

from dataclasses import dataclass
from typing import Self

from exactdocs.ingestion.module._absent._stores._no_tree import NoTree
from exactdocs.ingestion.ports.driven import GitRemote, LibraryIds, RepositoryTree
from exactdocs.ingestion.ports.driving import (
    CheckRepository,
    ListRepositoryRefs,
    PreviewRepository,
)
from exactdocs.ingestion.use_cases import (
    CheckRepositoryUseCase,
    ListRepositoryRefsUseCase,
    PreviewRepositoryUseCase,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class Repositories:
    """The ports that look at a repository and save nothing."""

    check_repository: CheckRepository
    """Validates a git URL and proposes a library ID, saving nothing."""
    list_repository_refs: ListRepositoryRefs
    """Lists a repository's branches and tags."""
    preview_repository: PreviewRepository
    """Lists the files an import would take, importing nothing."""

    @classmethod
    def build(
        cls, *, remote: GitRemote, library_ids: LibraryIds, tree: RepositoryTree | None
    ) -> Self:
        """Build the ports over the remote.

        Args:
            remote: Lists a repository's refs.
            library_ids: Tells which library IDs are taken.
            tree: Lists files; None disables previews.

        Returns:
            The ports.
        """
        return cls(
            check_repository=CheckRepositoryUseCase(remote=remote, library_ids=library_ids),
            list_repository_refs=ListRepositoryRefsUseCase(remote=remote),
            preview_repository=PreviewRepositoryUseCase(remote=remote, tree=tree or NoTree()),
        )
