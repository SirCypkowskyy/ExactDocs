"""The types of a job's fields: its ID and state, who queued it and why a sync failed."""

from dataclasses import dataclass
from enum import StrEnum
from typing import NewType

JobId = NewType("JobId", str)


class JobState(StrEnum):
    """Where a job is in its life. Only ``queued`` and ``running`` jobs are unfinished."""

    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELLED = "cancelled"
    """A person cancelled it: before it started, or it stopped at its next step boundary."""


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


@dataclass(frozen=True, slots=True, kw_only=True)
class Person:
    """The account of a person who asked for something, as it was when they asked.

    The name is kept with the ID, so a job still names who queued it after the account is gone.
    """

    id: str
    """The account's stable ID."""
    username: str
    """The account's user name, the name people see."""
    via: str | None = None
    """How the request came in when it was not the web UI or REST: ``mcp`` for an agent's
    ``add_docs`` (#613); ``None`` otherwise."""
