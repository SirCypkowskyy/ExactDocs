"""Who holds which role on a library, and the log of every change to it."""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum

from exactdocs.identity.models._accounts import AccountId
from exactdocs.identity.models._role_rules import LibraryRole, RoleRule


class SubjectKind(StrEnum):
    """Whom a library grant is for."""

    USER = "user"
    GROUP = "group"


@dataclass(frozen=True, slots=True, kw_only=True)
class LibraryGrant:
    """A role on one library, given to one account or to every member of one group."""

    library: str
    """The library ID (``/owner/repo``), lower-case."""
    kind: SubjectKind
    """Whether ``subject`` is an account ID or a group name."""
    subject: str
    """The account ID, or the group's name as ExactDocs stores it (``group_prefix`` included)."""
    role: LibraryRole
    """The role given."""


class AccessChange(StrEnum):
    """What changed about who may do what with a library (ACL-05)."""

    LIBRARY_CREATED = "library_created"
    """A person created the library and became its ``creator``."""
    GRANTED = "granted"
    """A user or a group got a role on the library, or another role than the one they had."""
    REVOKED = "revoked"
    """A user or a group lost their role on the library."""
    OWNERSHIP_TRANSFERRED = "ownership_transferred"
    """The ``creator`` role went to another account (the subject).

    The creators before, now admins, each get a ``granted`` event of their own.
    """
    LIBRARY_DELETED = "library_deleted"
    """The library was removed, and every grant on it with it."""
    RULE_ADDED = "rule_added"
    """An admin added a role rule (#577); the event names no library."""
    RULE_REMOVED = "rule_removed"
    """An admin removed a role rule; the event names no library."""


@dataclass(frozen=True, slots=True, kw_only=True)
class AccessEvent:
    """One entry of the access log: who changed which library's access, how and when.

    A ``library_deleted`` event has no subject or role. Every other change names the user or
    group it is about and the role it holds afterwards (``revoked``: the role taken away). An
    ``ownership_transferred`` event names the new ``creator`` as its subject.
    """

    id: str
    """Unique, and sorts in the order the events were recorded (a UUIDv7)."""
    library: str
    """The library ID (``/owner/repo``), lower-case."""
    at: datetime
    """When it happened."""
    actor: AccountId | None
    """The account that made the change; ``None`` when the instance did (CLI, a job)."""
    change: AccessChange
    """What happened."""
    kind: SubjectKind | None = None
    """Whether ``subject`` is an account ID or a group name; ``None`` for a deletion."""
    subject: str | None = None
    """The account ID or group name the change is about; ``None`` for a deletion."""
    role: LibraryRole | None = None
    """The role given, or the role taken away; ``None`` for a deletion."""
    previous_role: LibraryRole | None = None
    """The role the subject held before a ``granted`` or ``ownership_transferred`` change."""
    rule: RoleRule | None = None
    """The rule a ``rule_added`` or ``rule_removed`` event is about (its library is empty)."""

    def __post_init__(self) -> None:
        """Check that the event names a subject and a role exactly when it is about one.

        Raises:
            ValueError: A deletion or a rule change names a subject or role, another change
                lacks one, or a rule is named by anything but a rule change.
        """
        about_rule = self.change in {AccessChange.RULE_ADDED, AccessChange.RULE_REMOVED}
        if about_rule != (self.rule is not None):
            message = "a rule event, and only a rule event, names a rule"
            raise ValueError(message)
        about_someone = self.change is not AccessChange.LIBRARY_DELETED and not about_rule
        named = (self.kind, self.subject, self.role)
        if about_someone and None in named:
            message = f"a {self.change.value} event needs a subject and a role"
            raise ValueError(message)
        if not about_someone and (any(v is not None for v in named) or self.previous_role):
            message = f"a {self.change.value} event names no subject or role"
            raise ValueError(message)

    def sort_value(self, field: str) -> str:
        """Return what the event sorts by in the log sorted by ``field``.

        Args:
            field: One of ``ACCESS_LOG_SORT_FIELDS``.

        Returns:
            ``at`` as fixed-width UTC ISO 8601 text with microseconds (as the log stores it, so
            the text sorts in time order), or the library ID, or the change.

        Raises:
            ValueError: The log cannot be sorted by ``field``.
        """
        match field:
            case "at":
                return self.at.astimezone(UTC).isoformat(timespec="microseconds")
            case "library":
                return self.library
            case "change":
                return self.change.value
        message = f"the access log cannot be sorted by {field!r}"
        raise ValueError(message)


@dataclass(frozen=True, slots=True, kw_only=True)
class AccessLogFilter:
    """Which access events a page of the log is taken from."""

    library: str | None = None
    """Only this library's events (lower-case); ``None`` for every library."""
    changes: frozenset[AccessChange] | None = None
    """Only events of these changes; ``None`` for all."""
    newer_than: str | None = None
    """Only events recorded after the one with this ID."""
    actor: AccountId | None = None
    """Only events made by this account; ``None``: by anyone, the instance included."""
    subjects: frozenset[tuple[SubjectKind, str]] | None = None
    """Only events about one of these users (account IDs) or groups (names as stored);
    ``None``: about anyone, deletions included."""
    at_after: datetime | None = None
    """Only events that happened at or after this time."""
    at_before: datetime | None = None
    """Only events that happened before this time."""


def effective_role(grants: Iterable[LibraryGrant]) -> LibraryRole | None:
    """Return the highest role of the grants.

    Args:
        grants: The grants that apply to one account on one library.

    Returns:
        The highest role, or ``None`` without a grant.
    """
    return max((grant.role for grant in grants), key=lambda role: role.rank, default=None)
