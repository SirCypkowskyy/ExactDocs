"""Stored versions: syncing a library with its repository and queueing embedding."""

from pydantic import Field

from exactdocs.ingestion.dtos._base import Dto
from exactdocs.ingestion.models import (
    RefKind,
    SyncStatus,
)


class SyncLibraryCommand(Dto):
    """Re-sync the branch versions of a library (only those named in `refs`, when given)."""

    library: str = Field(min_length=1, max_length=200)
    """The canonical `/owner/repo`."""
    refs: tuple[str, ...] | None = None
    """Only the versions of these refs are checked (a push names one); null checks every one."""


class SyncedVersion(Dto):
    """What the re-sync did with one version of the library."""

    ref: str
    """The version's ref."""
    ref_kind: RefKind
    """Whether the ref is a tag, a branch or a commit."""
    status: SyncStatus
    """`queued`, `up_to_date`, `importing`, `pinned` or `failed`; see each value."""
    previous_commit_sha: str
    """The commit the version served before."""
    commit_sha: str
    """The branch tip now; for a tag or a commit, the commit it is pinned to."""
    job_id: str | None
    """The queued import; the import already in progress (`importing`); the failed job that records
    why the version could not be synced (`failed`); or the no-op job that cleared an earlier
    failure.
    """
    error_code: str | None = Field(default=None)
    """Why a `failed` version could not be synced: the error code of the job that failed, which
    can be any error's code, e.g. `ref_deleted` (the branch or tag is gone upstream), `tag_moved`
    (the tag names another commit now; it is re-imported only when confirmed, with
    `versions/reimport`), `unexpected` (its import could not be queued) or `repo_unreachable`;
    null otherwise.
    """
    error: str | None = Field(default=None)
    """The reason of a `failed` version, for people; null otherwise."""


class SyncedLibrary(Dto):
    """The outcome per version; ``queued`` ones have an import to poll by ``job_id``."""

    library_id: str
    """The library ID, `/owner/repo`."""
    versions: list[SyncedVersion]
    """Every version of the library."""


class QueueEmbeddingCommand(Dto):
    """Queue an ``embed`` job for every version the embedding model has not fully embedded."""

    library: str | None = Field(default=None, min_length=1)
    """Only this library's versions; every library's when null."""
    retry_cancelled: bool = Field(default=False)
    """Also the versions whose newest embedding a person cancelled: a person asks again. The
    start and the nightly upkeep leave those alone.
    """


class QueuedEmbedding(Dto):
    """How many ``embed`` jobs were queued."""

    queued: int
    """Jobs queued now."""
