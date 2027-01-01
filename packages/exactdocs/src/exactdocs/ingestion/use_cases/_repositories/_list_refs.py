"""List a repository's branches and tags."""

from dataclasses import dataclass

from exactdocs.ingestion.constants import MAX_LISTED_REFS
from exactdocs.ingestion.dtos import ListRepositoryRefsQuery, RefOut, RepositoryRefs
from exactdocs.ingestion.models import RefKind, RepositoryUrl, ref_tips
from exactdocs.ingestion.ports.driven import (
    CredentialVault,
    GitHubApp,
    GitRemote,
)
from exactdocs.ingestion.use_cases._credentials import checked_credential, replacement_credential


@dataclass(frozen=True, slots=True, kw_only=True)
class ListRepositoryRefsUseCase:
    """Implements ``ports.driving.ListRepositoryRefs``."""

    remote: GitRemote
    """Lists a repository's refs."""
    github_app: GitHubApp
    """Reads repositories when the client chose the instance's GitHub App."""
    vault: CredentialVault
    """Knows which repository a library is read from."""

    async def __call__(self, query: ListRepositoryRefsQuery) -> RepositoryRefs:
        """Parse the URL and list what the remote advertises, at most ``MAX_LISTED_REFS`` each.

        A credential is only used for this one listing: nothing is stored.

        Args:
            query: The URL and, optionally, a credential and the library it is for.

        Returns:
            The default branch, the branches and the tags.
        """
        repository = RepositoryUrl.parse(query.url)
        sent, app = query.credential, self.github_app
        if query.library is None:
            credential = await checked_credential(sent, repository, app)
        else:
            credential = await replacement_credential(
                sent, query.library, repository, vault=self.vault, github_app=app
            )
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
