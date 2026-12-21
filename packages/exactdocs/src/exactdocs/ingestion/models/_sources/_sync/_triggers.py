"""What keeps a library up to date on its own: the scheduled check, the push webhook.

And what they report: what a re-sync did, what a check imports and what a push changed.
"""

from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from enum import StrEnum
from fnmatch import fnmatchcase
from typing import Self

from exactdocs.ingestion.constants import (
    DEFAULT_INTERVAL_MINUTES,
    DEFAULT_KEEP_LAST,
    MAX_CHECK_ERROR,
    MAX_INTERVAL_MINUTES,
    MAX_KEEP_LAST,
    MAX_TAG_PATTERN,
    MIN_INTERVAL_MINUTES,
)
from exactdocs.ingestion.errors import InvalidAutoSyncError
from exactdocs.ingestion.kinds import RefKind
from exactdocs.ingestion.models._sources._git._refs import ResolvedRef


class SyncStatus(StrEnum):
    """What a re-sync did with one version."""

    QUEUED = "queued"
    """The branch moved: an import of the new tip was queued."""
    UP_TO_DATE = "up_to_date"
    """The branch did not move: nothing was queued."""
    IMPORTING = "importing"
    """An import of this branch is already queued or running: nothing was queued for it."""
    PINNED = "pinned"
    """A tag or a commit never moves: it is not synced."""
    FAILED = "failed"
    """The branch is gone upstream: the version keeps what it served; the failure is on a job."""
    CANCELLED = "cancelled"
    """The scheduled check left the branch alone: a person cancelled its sync to this same tip."""


@dataclass(frozen=True, slots=True, kw_only=True)
class AutoSync:
    """When and how a library is checked on its own: new tags imported, branches re-synced.

    Every ``interval_minutes`` the scheduled check asks the remote for its refs once. With a
    ``tag_pattern`` (a glob over tag names, ``v*``), tags it matches that have a version order
    (``v1.4.0``, ``2.1``) become ``auto`` versions, and of those only the newest ``keep_last``
    are kept: older ``auto`` versions are removed once their replacements are versions,
    ``manual`` ones and the pinned default never. With
    ``sync_branches`` every branch version is re-synced as ``SyncLibrary`` would. ``checked_at``
    is when the last check ended (``None``: at the next tick) and ``last_error`` what it could
    not do.
    """

    library: str
    """The library ID."""
    tag_pattern: str | None = None
    """A case-sensitive glob over tag names; ``None`` imports no tag."""
    keep_last: int = DEFAULT_KEEP_LAST
    """How many ``auto`` versions are kept, the newest."""
    interval_minutes: int = DEFAULT_INTERVAL_MINUTES
    """Minutes between two checks."""
    sync_branches: bool = False
    """Whether every branch version is re-synced at each check."""
    checked_at: datetime | None = None
    """When the last check ended."""
    last_error: str | None = None
    """What the last check could not do, cut to ``MAX_CHECK_ERROR`` characters."""
    revision: str = ""
    """Changes on every save of the settings: a check records itself only on the one it read."""

    def __post_init__(self) -> None:
        """Refuse a tag pattern, retention or interval out of range.

        Raises:
            InvalidAutoSyncError: A setting cannot be used.
        """
        pattern = self.tag_pattern
        if pattern is not None and (
            not pattern
            or len(pattern) > MAX_TAG_PATTERN
            or not all(c.isprintable() and not c.isspace() for c in pattern)
        ):
            message = f"a tag pattern is 1 to {MAX_TAG_PATTERN} characters without spaces"
            raise InvalidAutoSyncError(message)
        if not 1 <= self.keep_last <= MAX_KEEP_LAST:
            message = f"keep_last must be between 1 and {MAX_KEEP_LAST}"
            raise InvalidAutoSyncError(message)
        if not MIN_INTERVAL_MINUTES <= self.interval_minutes <= MAX_INTERVAL_MINUTES:
            message = (
                f"interval_minutes must be between {MIN_INTERVAL_MINUTES} "
                f"and {MAX_INTERVAL_MINUTES}"
            )
            raise InvalidAutoSyncError(message)

    def matches(self, tag: str) -> bool:
        """Tell whether the tag is one to import automatically (case-sensitive glob).

        Args:
            tag: A tag name.

        Returns:
            True when ``tag_pattern`` matches it.
        """
        return self.tag_pattern is not None and fnmatchcase(tag, self.tag_pattern)

    @property
    def next_check_at(self) -> datetime | None:
        """When the library is due again; ``None``: at the next tick of the schedule."""
        if self.checked_at is None:
            return None
        return self.checked_at + timedelta(minutes=self.interval_minutes)

    def is_due(self, now: datetime) -> bool:
        """Tell whether the scheduled check should look at the library ``now``.

        Args:
            now: The time of the tick.

        Returns:
            True when it was never checked or its interval has passed.
        """
        due = self.next_check_at
        return due is None or now >= due

    def checked(self, now: datetime, error: str | None) -> Self:
        """Record that a check ended at ``now``, with what it could not do.

        Args:
            now: The time the check ended.
            error: What it could not do; ``None`` when it did everything.

        Returns:
            The schedule with the check recorded.
        """
        if error is not None and len(error) > MAX_CHECK_ERROR:
            error = error[: MAX_CHECK_ERROR - 1] + "…"
        return replace(self, checked_at=now, last_error=error)


@dataclass(frozen=True, slots=True, kw_only=True)
class AutoImportPlan:
    """What one scheduled check does with a library's tags."""

    imports: tuple[ResolvedRef, ...] = ()
    """Tags to import as ``auto`` versions, oldest first."""
    removals: tuple[str, ...] = ()
    """``auto`` versions that fell out of the newest ``keep_last``."""


class WebhookProvider(StrEnum):
    """The forge a webhook delivery comes from, told by its headers."""

    GITHUB = "github"
    GITLAB = "gitlab"
    BITBUCKET = "bitbucket"


@dataclass(frozen=True, slots=True, kw_only=True)
class Webhook:
    """A library's webhook: the shared secret its forge proves its deliveries with."""

    library: str
    """The library ID."""
    secret: str = field(repr=False)
    """The shared secret (URL-safe text); never logged or shown again after it is created."""
    created_at: datetime
    """When it was created (or last rotated)."""


@dataclass(frozen=True, slots=True, kw_only=True)
class WebhookDelivery:
    """One delivery a forge made, remembered so a redelivery is not acted on twice."""

    library: str
    """The library ID."""
    provider: WebhookProvider
    """The forge."""
    delivery_id: str
    """The forge's ID of the delivery."""
    received_at: datetime
    """When it was accepted."""


@dataclass(frozen=True, slots=True, kw_only=True)
class PushedRef:
    """A branch or tag a push changed, by name only: the job lists the remote itself."""

    kind: RefKind
    """``branch`` or ``tag``."""
    name: str
    """The branch or tag name, without ``refs/heads/`` or ``refs/tags/``."""
    deleted: bool = False
    """The push deleted it."""


@dataclass(frozen=True, slots=True, kw_only=True)
class PushEvent:
    """What a delivery says: its ID and the refs it pushed (none for a ping or another event)."""

    delivery_id: str
    """The forge's ID of the delivery."""
    refs: tuple[PushedRef, ...] = ()
    """The branches and tags pushed, in the payload's order."""
