"""The types of a job's fields: its ID, and why a sync failed (its state is in ``kinds``)."""

from enum import StrEnum
from typing import NewType

JobId = NewType("JobId", str)


class SyncErrorCode(StrEnum):
    """Why a re-sync could not bring a version up to date; stable, clients may branch on it.

    The version keeps serving what it had in every case: these say which upstream problem it was.
    """

    REPO_UNREACHABLE = "repo_unreachable"
    """The repository cannot be read: deleted, made private, moved, or the server is down."""
    AUTH_FAILED = "auth_failed"
    """The server refused the credential (expired, revoked) or the stored one cannot be read."""
    REF_DELETED = "ref_deleted"
    """The branch or tag the version follows is no longer in the repository."""
    TAG_MOVED = "tag_moved"
    """The tag now points at another commit; it is reported, never re-imported by a sync."""
