"""An imported version of a library: its kind, its origin and the commit it is pinned to."""

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

from exactdocs.catalog.constants import _OBJECT_ID
from exactdocs.catalog.errors import InvalidCommitShaError, InvalidImportTimeError
from exactdocs.catalog.models._ids import VersionRef


class RefKind(StrEnum):
    """What a version was imported from."""

    __module__ = "exactdocs.catalog.models"  # the OpenAPI key names it
    TAG = "tag"
    BRANCH = "branch"
    COMMIT = "commit"


class VersionOrigin(StrEnum):
    """Who asked for a version: a person, or the scheduled check (which may prune its own)."""

    __module__ = "exactdocs.catalog.models"  # the OpenAPI key names it
    MANUAL = "manual"
    AUTO = "auto"


@dataclass(frozen=True, slots=True, kw_only=True)
class Version:
    """One imported version of a library: a ref pinned to the commit it was resolved to."""

    ref: VersionRef
    """The ref it was imported from."""
    kind: RefKind
    """Whether the ref is a tag, a branch or a commit."""
    commit_sha: str
    """The full commit SHA the ref resolved to at import."""
    imported_at: datetime
    """When it was last imported; timezone-aware."""
    origin: VersionOrigin = VersionOrigin.MANUAL
    """Set by the version's first import and never changed by a later one."""

    def __post_init__(self) -> None:
        """Check the commit SHA and the import time.

        Raises:
            InvalidCommitShaError: The SHA is not a full lower-case object ID.
            InvalidImportTimeError: The import time has no time zone.
        """
        if not _OBJECT_ID.fullmatch(self.commit_sha):
            raise InvalidCommitShaError(self.commit_sha)
        if self.imported_at.tzinfo is None:
            raise InvalidImportTimeError
