"""Work on versions: adding, re-importing, syncing, removing, tagging, queueing embedding."""

from typing import Annotated, Self

from pydantic import Field

from exactdocs.ingestion.constants._dtos import (
    _CONTEXT7,
    _CONTEXT7_WARNING,
    _CREDENTIAL_DESCRIPTION,
)
from exactdocs.ingestion.dtos._additions import Context7Out
from exactdocs.ingestion.dtos._base import Dto
from exactdocs.ingestion.dtos._jobs import JobSummary
from exactdocs.ingestion.dtos._repositories import CredentialIn
from exactdocs.ingestion.models import (
    RefKind,
    ResolvedRef,
    SyncStatus,
)
from exactdocs_kernel import (
    MAX_PATH,
    MAX_TAG_INPUT,
    MAX_TAGS,
)


class _PinnedImport(Dto):
    """A ref pinned to its commit and the import queued for it."""

    library_id: str
    """The library ID, `/owner/repo`."""
    ref: str
    """The tag or branch name, or the full SHA of a commit."""
    ref_kind: RefKind
    """Whether the ref is a tag, a branch or a commit."""
    commit_sha: str
    """The full SHA of the commit the ref was pinned to: what the import takes."""
    job_id: str
    """The queued import (`/jobs/{id}`)."""

    @classmethod
    def of(cls, library_id: str, resolved: ResolvedRef, job: JobSummary) -> Self:
        """Combine the pieces of a queued import.

        Args:
            library_id: The library ID.
            resolved: The ref and its commit.
            job: The queued import.

        Returns:
            The pinned import.
        """
        return cls(
            library_id=library_id,
            ref=resolved.name,
            ref_kind=resolved.kind,
            commit_sha=resolved.commit_sha,
            job_id=job.id,
        )


class AddedLibrary(_PinnedImport):
    """The new library, the commit its ref was pinned to, and the queued import."""

    include_paths: list[str] = Field(default_factory=list)
    """The library's paths: the ones sent, else those of `context7.json`."""
    exclude_paths: list[str] = Field(default_factory=list)
    """The library's exclusions: the ones sent, else those of `context7.json`."""
    context7: Context7Out | None = Field(default=None, description=_CONTEXT7)
    """The repository's `context7.json`; its schema description is ``_CONTEXT7``."""
    context7_warning: str | None = Field(default=None, description=_CONTEXT7_WARNING)
    """Why `context7.json` is ignored; its schema description is ``_CONTEXT7_WARNING``."""


class AddVersionBody(Dto):
    """The request body of adding a version; the library is in the path."""

    ref: str = Field(min_length=1, max_length=255)
    """A tag, a branch or a full or short commit SHA."""
    credential: CredentialIn | None = Field(
        default=None,
        description=_CREDENTIAL_DESCRIPTION + " Replaces the library's stored credential; "
        "needed again when it answers `credentials_required`.",
    )
    """A credential for the version's import; its schema description is built from
    ``_CREDENTIAL_DESCRIPTION``.
    """


class AddVersionCommand(AddVersionBody):
    """Import another version of an existing library, with the library's own settings."""

    library: str = Field(min_length=1, max_length=200)
    """The canonical `/owner/repo`."""
    include_paths: list[str] | None = Field(default=None, min_length=1)
    """Replace include paths for a retry before the library has an imported version."""


class AddedVersion(_PinnedImport):
    """The existing library, the commit the new version's ref was pinned to, and its import."""


class ReimportVersionBody(Dto):
    """The request body of re-importing a version; the library is in the path."""

    ref: str = Field(min_length=1, max_length=255)
    """The tag version to re-import, e.g. `v1.4.0`."""


class ReimportVersionCommand(ReimportVersionBody):
    """Re-import a tag version that moved upstream, at the commit the tag names now."""

    library: str = Field(min_length=1, max_length=200)
    """The canonical `/owner/repo`."""


class ReimportedVersion(Dto):
    """The tag version whose re-import is queued, and the commits it moves between."""

    library_id: str
    """The library ID, `/owner/repo`."""
    ref: str
    """The tag."""
    ref_kind: RefKind
    """Always `tag`: only a tag version is re-imported."""
    previous_commit_sha: str
    """The commit the version served until now."""
    commit_sha: str
    """The commit the tag names now, which the import takes."""
    job_id: str
    """The queued import (`/jobs/{id}`)."""


class RemoveVersionCommand(Dto):
    """Remove one version of a library everywhere and free its content."""

    library: str = Field(min_length=1)
    """`/owner/repo`, any letter case."""
    ref: str = Field(min_length=1)
    """The version's ref, as imported (case-sensitive)."""


class RemoveLibraryCommand(Dto):
    """Remove a library, with all its versions, everywhere and free its content."""

    library: str = Field(min_length=1)
    """`/owner/repo`, any letter case."""


class ManualTagsIn(Dto):
    """The tags to set by hand on an article path; they replace its earlier manual tags."""

    tags: list[Annotated[str, Field(max_length=MAX_TAG_INPUT)]] = Field(max_length=MAX_TAGS)
    """Normalized like every tag (lower-case, trimmed, deduplicated). Empty removes them."""


class TagArticleCommand(ManualTagsIn):
    """Set the manual tags of `path` for every version of `library`."""

    library: str = Field(min_length=1)
    """`/owner/repo`, any letter case."""
    path: str = Field(min_length=1, max_length=MAX_PATH)
    """The article's repository path, e.g. `docs/install.md`."""


class TaggedArticle(Dto):
    """The manual tags of a path as stored: every version's article at that path carries them.

    So does, in a later version, the article git saw it renamed to.
    """

    library: str
    """The library ID, `/owner/repo`."""
    path: str
    """The article's repository path."""
    tags: list[str]
    """The path's manual tags, normalized; empty when it has none."""


class RemovalResult(Dto):
    """A removal is done for readers when this is returned; the disk is freed by a job."""

    library: str
    """The library ID, `/owner/repo`."""
    ref: str | None
    """The removed version; null when a library was removed."""
    default_version: str | None
    """What `/owner/repo` means now; null when no version is left."""
    collection_job_id: str | None
    """The job that frees the content (`/jobs/{id}`); null if it was not queued."""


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
    """Why a `failed` version could not be synced: `ref_deleted` (the branch or tag is gone
    upstream), `tag_moved` (the tag names another commit now; it is re-imported only when
    confirmed, with `versions/reimport`) or `unexpected` (its import could not be queued); null
    otherwise.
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
