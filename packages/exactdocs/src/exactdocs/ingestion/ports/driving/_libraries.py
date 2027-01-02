"""Libraries and their jobs, as the REST API and the MCP tools ask for them."""

from typing import Protocol

from exactdocs.ingestion.dtos import (
    AddedLibrary,
    AddedVersion,
    AddLibraryCommand,
    AddVersionCommand,
    CancelJobCommand,
    GetJobQuery,
    GetLibraryAccessQuery,
    JobList,
    JobStats,
    JobStatsQuery,
    JobSummary,
    LatestJobs,
    LibraryAccess,
    ListJobsQuery,
    ListLibraryJobsQuery,
    ReimportedVersion,
    ReimportVersionCommand,
    ReplaceCredentialCommand,
    SyncedLibrary,
    SyncLibraryCommand,
    TagArticleCommand,
    TaggedArticle,
    UpdatedLibrarySettings,
    UpdateLibrarySettingsCommand,
)


class GetJob(Protocol):
    """Fetch one job; raises ``JobNotFoundError`` when it does not exist."""

    async def __call__(self, query: GetJobQuery) -> JobSummary:
        """Run the use case.

        Args:
            query: The job's ID.

        Returns:
            The job.
        """
        ...


class CancelJob(Protocol):
    """Cancel a queued or running job (contributor on its library; operators always may).

    A queued job is cancelled at once and never starts; a running one stops at its next step
    boundary, keeping what it finished. Asking again while it stops answers the same job.
    """

    async def __call__(self, command: CancelJobCommand) -> JobSummary:
        """Run the use case.

        Args:
            command: The job's ID and who cancels it.

        Returns:
            The job: ``cancelled``, or ``running`` with ``cancelled_at`` set while it stops.
        """
        ...


class GetLibraryAccess(Protocol):
    """Say whether a library is private (has a stored credential)."""

    async def __call__(self, query: GetLibraryAccessQuery) -> LibraryAccess:
        """Run the use case.

        Args:
            query: The library.

        Returns:
            Whether it has a stored credential.
        """
        ...


class ReplaceCredential(Protocol):
    """Read a library's repository with another credential from now on; its versions stay.

    Nothing changes when the new credential cannot read the repository: raises what checking a
    repository raises.
    """

    async def __call__(self, command: ReplaceCredentialCommand) -> LibraryAccess:
        """Run the use case.

        Args:
            command: The library and its new credential.

        Returns:
            The library's access: private.
        """
        ...


class ListJobs(Protocol):
    """List a page of the jobs of every library the caller may read, filtered and sorted."""

    async def __call__(self, query: ListJobsQuery) -> JobList:
        """Run the use case.

        Args:
            query: The filters, the sort, the page size and where the page starts.

        Returns:
            The page, the next cursor and the count of every match.
        """
        ...


class ListLibraryJobs(Protocol):
    """List a page of a library's jobs, newest first."""

    async def __call__(self, query: ListLibraryJobsQuery) -> JobList:
        """Run the use case.

        Args:
            query: The library, the page size and where the page starts.

        Returns:
            The page, and the cursor of the next one.
        """
        ...


class ListLatestJobs(Protocol):
    """List the newest job of every (library, version)."""

    async def __call__(self) -> LatestJobs:
        """Run the use case.

        Returns:
            The newest job of each (library, version).
        """
        ...


class GetJobStats(Protocol):
    """Count the jobs queued on each UTC day of a range, by current state and by kind.

    Every library's jobs count: the route is for operators. Raises ``InvalidStatsRangeError``
    for a range that ends before it starts or covers more than ``MAX_STATS_DAYS`` days.
    """

    async def __call__(self, query: JobStatsQuery) -> JobStats:
        """Run the use case.

        Args:
            query: The days.

        Returns:
            One entry per day of the range, a day without jobs counting 0.
        """
        ...


class AddLibrary(Protocol):
    """Create a library, pin its ref to a commit and queue the import.

    Raises what ``CheckRepository`` raises, plus ``InvalidPathPatternError``, ``UnknownRefError``
    and ``AmbiguousRefError``. Nothing is stored unless all of it checks out.
    """

    async def __call__(self, command: AddLibraryCommand) -> AddedLibrary:
        """Run the use case.

        Args:
            command: The repository, the ref, the paths and the settings of the new library.

        Returns:
            The new library and its queued import.
        """
        ...


class AddVersion(Protocol):
    """Pin a ref of an existing library to a commit and queue its import.

    Raises ``NotFoundError`` for an unknown library, ``VersionExistsError`` when it already has
    that ref, and what ``AddLibrary`` raises for the ref. Nothing is queued unless all checks out.
    """

    async def __call__(self, command: AddVersionCommand) -> AddedVersion:
        """Run the use case.

        Args:
            command: The library and the ref to add.

        Returns:
            The pinned version and its queued import.
        """
        ...


class ReimportVersion(Protocol):
    """Re-import a tag version at the commit the tag names now: the confirmation of ``tag_moved``.

    Raises ``NotFoundError`` for an unknown library or version, ``NotATagError`` for a branch or
    commit version, ``VersionImportingError`` when an import of it is queued or running,
    ``RefDeletedError`` when the tag is gone upstream, ``TagNotMovedError`` when it still names
    the commit the version serves, and what ``CheckRepository`` raises when the remote cannot be
    read. Nothing is queued unless all of it checks out; the version keeps serving until then.
    """

    async def __call__(self, command: ReimportVersionCommand) -> ReimportedVersion:
        """Run the use case.

        Args:
            command: The library and the tag version.

        Returns:
            The commit the tag names now and the queued import.
        """
        ...


class SyncLibrary(Protocol):
    """Re-sync a library: queue an import for each branch version whose tip moved.

    Commits and tags that still name their commit are reported as pinned, a branch that did not
    move as up to date, a branch whose import is queued or running as importing; a branch or tag
    gone upstream (``ref_deleted``) or a tag that moved (``tag_moved``, re-imported only through
    ``ReimportVersion``) as failed, with the code on a failed job. Raises ``NotFoundError`` for
    an unknown library, ``VersionImportingError`` when an import is running and nothing could be
    queued, and ``SyncFailedError`` (``repo_unreachable`` or ``auth_failed``, plus the IDs of the
    failed jobs that record it) when the remote cannot be read: the versions keep what they served.
    """

    async def __call__(self, command: SyncLibraryCommand) -> SyncedLibrary:
        """Run the use case.

        Args:
            command: The library to sync.

        Returns:
            What happened to each version.
        """
        ...


class TagArticle(Protocol):
    """Tag an article path by hand, for every version of its library (TAG-01).

    The tags replace the path's earlier manual tags (none removes them) and combine with the
    imported ones of the article at that path in each version, and of the article git saw it
    renamed to in later versions; later imports get them too. Listings, tag counts and search
    see them when this returns: the chunks' tag copies are refreshed, nothing is chunked again.

    Raises a not-found error for an unknown library and a validation error for a malformed path
    or a value that cannot be a tag.
    """

    async def __call__(self, command: TagArticleCommand) -> TaggedArticle:
        """Run the use case.

        Args:
            command: The library, the article path and its new manual tags.

        Returns:
            The path with its manual tags now.
        """
        ...


class UpdateLibrarySettings(Protocol):
    """Replace a library's paths, tag rules and chunking, then re-process every version in one job.

    Chunking left out keeps the stored one. Changed paths queue a ``reprocess`` job: each
    version is fetched again at the commit it serves (a branch is not synced) and re-imported
    with the new settings; a changed chunking queues a ``rechunk`` job, which cuts (and re-tags)
    each version's stored text again without fetching; only tag rules changed queue a ``retag``
    job, which re-tags each version from its stored articles without fetching. Either way each
    version switches to its new state at once and keeps serving the old one until then, or for
    good when its re-processing fails. Settings equal to the stored ones change nothing: they
    queue the library's widest failed re-processing again, else nothing. Raises a not-found
    error for an unknown library and ``InvalidPathPatternError`` / ``InvalidTagError`` /
    ``InvalidChunkingConfigError`` for invalid settings (nothing is stored).
    """

    async def __call__(self, command: UpdateLibrarySettingsCommand) -> UpdatedLibrarySettings:
        """Run the use case.

        Args:
            command: The library and its new settings.

        Returns:
            The settings as stored and the queued job, if any.
        """
        ...
