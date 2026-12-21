"""The access log: who changed which roles and grants, and when."""

from datetime import UTC, datetime
from typing import Annotated, Literal, Self

from pydantic import (
    Field,
    StringConstraints,
    WithJsonSchema,
    field_validator,
)

from exactdocs.identity.constants import (
    ACCESS_LOG_DEFAULT_SORT,
    ACCESS_LOG_SORT_FIELDS,
)
from exactdocs.identity.dtos._base import Dto, LibraryId
from exactdocs.identity.dtos._role_rules import RoleRuleSummary
from exactdocs.identity.models import (
    AccessEvent,
    LibraryRole,
    SubjectKind,
)
from exactdocs_kernel import (
    DEFAULT_LIMIT,
    MAX_LIMIT,
    MAX_NAME,
    MAX_OFFSET,
    sort_schema,
)

_Change = Literal[
    "library_created",
    "granted",
    "revoked",
    "ownership_transferred",
    "library_deleted",
    "rule_added",
    "rule_removed",
]


type AccessLogSort = Annotated[
    str, StringConstraints(max_length=MAX_NAME), WithJsonSchema(sort_schema(ACCESS_LOG_SORT_FIELDS))
]
"""A sort of a library's access log as a request names it, by a field of
``ACCESS_LOG_SORT_FIELDS``. The value stays the text that was sent, and the use case answers an
unknown field with a 422."""


class LibraryAccessLogQuery(Dto):
    """How a page of one library's access log is filtered, sorted and paged (newest first)."""

    limit: Annotated[int, Field(ge=1, le=MAX_LIMIT)] = DEFAULT_LIMIT
    """How many events per page."""
    cursor: str | None = None
    """Opaque: only ever a `next_cursor`; absent for the first page. It only works with the
    `sort` and filters of the request that returned it (another `sort` is a 422
    `invalid_cursor`)."""
    offset: Annotated[int, Field(ge=0, le=MAX_OFFSET)] | None = None
    """Jump to a page: skip this many matches, in the order and with the filters of the cursor
    walk. Not with `cursor`; the page's `next_cursor` goes on from it."""
    sort: AccessLogSort | None = Field(
        default=None,
        description=(
            "The sort field; prefix `-` for descending. "
            f"Default: `{ACCESS_LOG_DEFAULT_SORT}` (newest first). Ties go by the event's ID "
            "(the order it was recorded in), in the same direction. An unknown field is a 422."
        ),
    )
    """The sort field; its schema lists each field of ``ACCESS_LOG_SORT_FIELDS``."""
    change: list[_Change] | None = Field(
        default=None, description="Only events of these changes; repeat for several."
    )
    """Only events of these changes."""
    actor: str | None = Field(
        default=None,
        min_length=1,
        max_length=MAX_NAME,
        description=(
            "Only changes made by this person: a username (any case), or the account ID the "
            "log shows as `actor` for an account that no longer exists. Changes the instance "
            "made (`actor` null) never match."
        ),
    )
    """Who made the change, as the log shows it."""
    subject: str | None = Field(
        default=None,
        min_length=1,
        max_length=MAX_NAME,
        description=(
            "Only changes about this user or group: a username (any case), the account ID the "
            "log shows as `subject` for an account that no longer exists, or a group name "
            "(exact case, as the log shows it). A user and a group of the same name both "
            "match. Deletions, which are about nobody, never match."
        ),
    )
    """Who the change is about, as the log shows it."""
    at_after: datetime | None = None
    """Only events that happened at or after this time (ISO 8601; no offset means UTC)."""
    at_before: datetime | None = None
    """Only events that happened before this time (ISO 8601; no offset means UTC)."""

    @field_validator("at_after", "at_before")
    @classmethod
    def _utc(cls, value: datetime | None) -> datetime | None:
        """Read a time without an offset as UTC.

        Args:
            value: The time as sent.

        Returns:
            The time with an offset, or ``None``.
        """
        return value if value is None or value.tzinfo else value.replace(tzinfo=UTC)


class AccessLogQuery(LibraryAccessLogQuery):
    """How a page of the instance's access log is filtered, sorted and paged (newest first)."""

    library: LibraryId | None = None
    """Only the events of this library (`/owner/repo`, any case), removed ones included."""


class ListLibraryAccessLogQuery(LibraryAccessLogQuery):
    """Read one library's access log, asked by a caller."""

    caller_id: str
    """The account that asks."""
    library: str
    """The library ID."""


class ListAccessLogQuery(AccessLogQuery):
    """Read the instance's access log, asked by a caller."""

    caller_id: str
    """The account that asks."""


class AccessEventSummary(Dto):
    """One entry of the access log as the outside world sees it."""

    id: str
    """The event's ID."""
    library: str
    """The library ID (`/owner/repo`, lower-case)."""
    at: datetime
    """When it happened."""
    actor: str | None
    """The username of who made the change; null when the instance did (CLI, a job)."""
    change: _Change
    """What happened: `library_created`, `granted` (a new role, or another one than before),
    `revoked`, `ownership_transferred`, `library_deleted`, or a role rule's `rule_added` or
    `rule_removed`."""
    kind: SubjectKind | None
    """Whether `subject` is a username or a group name; null for a deletion."""
    subject: str | None
    """The username or group name the change is about; null for a deletion. An
    `ownership_transferred` event names the new creator."""
    role: LibraryRole | None
    """The role given, or the role taken away (`revoked`); null for a deletion."""
    previous_role: LibraryRole | None
    """The role the subject held before; null when it held none."""
    rule: RoleRuleSummary | None = None
    """The rule a `rule_added` or `rule_removed` event is about; such an event's `library` is
    empty."""

    @classmethod
    def from_model(cls, event: AccessEvent, *, actor: str | None, subject: str | None) -> Self:
        """Map an event to its boundary representation.

        Args:
            event: The event.
            actor: What to show as its actor (a username, not an account ID).
            subject: What to show as its subject (a user's name, not its ID).

        Returns:
            Its summary.
        """
        return cls(
            id=event.id,
            library=event.library,
            at=event.at,
            actor=actor,
            change=event.change.value,
            kind=event.kind,
            subject=subject,
            role=event.role,
            previous_role=event.previous_role,
            rule=None if event.rule is None else RoleRuleSummary.from_model(event.rule),
        )


class AccessLogPage(Dto):
    """A page of the access log, newest first unless sorted otherwise."""

    events: list[AccessEventSummary]
    """The events of this page."""
    next_cursor: str | None
    """Pass as `cursor` (with the same `sort` and filters) to get the next page; null on the
    last page."""
    total: int
    """How many events match the filters, across every page."""
