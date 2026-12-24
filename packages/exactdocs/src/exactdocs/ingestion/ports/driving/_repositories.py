"""Looking at a repository before it is added, and the sources file, for the REST API."""

from typing import Protocol

from exactdocs.ingestion.dtos import (
    AppliedSources,
    ApplySourcesCommand,
    CheckedRepository,
    CheckRepositoryCommand,
    ListRepositoryRefsQuery,
    PlanSourcesCommand,
    PreviewRepositoryCommand,
    RepositoryPreview,
    RepositoryRefs,
    SourcesPlanOut,
)


class CheckRepository(Protocol):
    """Validate a pasted git URL and propose a library ID, saving nothing.

    Raises ``InvalidRepositoryUrlError``, ``LibraryIdTakenError`` (checked before any network
    traffic), ``NotAGitRepositoryError``, ``RepositoryUnreachableError`` or
    ``RepositoryAuthRequiredError``.
    """

    async def __call__(self, command: CheckRepositoryCommand) -> CheckedRepository:
        """Run the use case.

        Args:
            command: The pasted URL and, optionally, the library ID and credential to use.

        Returns:
            The host, the proposed library ID, the default branch and the SSH host key.
        """
        ...


class ListRepositoryRefs(Protocol):
    """List a repository's branches and tags; raises what ``CheckRepository`` raises."""

    async def __call__(self, query: ListRepositoryRefsQuery) -> RepositoryRefs:
        """Run the use case.

        Args:
            query: The repository URL and, optionally, a credential.

        Returns:
            The default branch, the branches and the tags.
        """
        ...


class PreviewRepository(Protocol):
    """List the files an import of (URL, ref, patterns) would take, importing nothing.

    Raises what ``AddLibrary`` raises, plus ``CommitUnavailableError`` and
    ``TreeTooLargeError`` from the tree fetch. Nothing is stored.
    """

    async def __call__(self, command: PreviewRepositoryCommand) -> RepositoryPreview:
        """Run the use case.

        Args:
            command: The repository, the ref and the paths an import would use.

        Returns:
            The files an import would take and the ones it would leave out.
        """
        ...


class PlanSources(Protocol):
    """Compare a sources file with the instance; nothing is written and nothing is queued.

    The diff has four parts: ``create`` (declared libraries that do not exist), ``update`` (per
    library, each managed setting that changes, the refs to add, the scheduled-check change, the
    job the settings change queues and the ``manual`` versions it does not declare),
    ``unchanged`` and ``undeclared``; plus per-entry ``errors`` such as ``source_mismatch``. The
    git remote is not asked: a ref that does not exist fails at apply. Raises
    ``InvalidSourcesError`` for a setting the server cannot store.
    """

    async def __call__(self, command: PlanSourcesCommand) -> SourcesPlanOut:
        """Run the use case.

        Args:
            command: The file and whether to prune.

        Returns:
            The plan.
        """
        ...


class ApplySources(Protocol):
    """Plan again and apply it library by library: creations, then updates, then removals.

    Removals (undeclared libraries and ``manual`` versions) happen only with ``prune``. One
    library failing does not stop the others; its outcome carries the error. A second apply of
    the same file, even while the first one's imports are queued, writes nothing.
    """

    async def __call__(self, command: ApplySourcesCommand) -> AppliedSources:
        """Run the use case.

        Args:
            command: The file and whether to prune.

        Returns:
            The plan and the outcome per library.
        """
        ...
