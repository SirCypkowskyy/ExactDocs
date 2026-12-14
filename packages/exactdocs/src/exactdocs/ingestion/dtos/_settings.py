"""Library settings and the auto-sync schedule; a managed setting as stored and as declared."""

from datetime import datetime
from typing import Annotated, Self

from pydantic import Field

from exactdocs.ingestion.constants import (
    DEFAULT_INTERVAL_MINUTES,
    DEFAULT_KEEP_LAST,
    MAX_INTERVAL_MINUTES,
    MAX_KEEP_LAST,
    MAX_TAG_PATTERN,
    MAX_TAG_RULES,
    MIN_INTERVAL_MINUTES,
)
from exactdocs.ingestion.dtos._additions import AddLibraryCommand, ChunkingIn, TagRuleIn
from exactdocs.ingestion.dtos._base import Dto
from exactdocs.ingestion.models import (
    AutoSync,
    SettingsChange,
)


class AutoSyncIn(Dto):
    """How a library is checked on its own; the whole set (what is left out takes its default)."""

    tag_pattern: str | None = Field(default=None, min_length=1, max_length=MAX_TAG_PATTERN)
    """A glob over tag names (`v*`, `release-1.*`), case-sensitive: matching tags with a version
    order become `auto` versions. Null imports no tag.
    """
    keep_last: Annotated[int, Field(ge=1, le=MAX_KEEP_LAST)] = Field(default=DEFAULT_KEEP_LAST)
    """How many `auto` versions are kept, the newest; older ones are removed."""
    interval_minutes: Annotated[int, Field(ge=MIN_INTERVAL_MINUTES, le=MAX_INTERVAL_MINUTES)] = (
        Field(default=DEFAULT_INTERVAL_MINUTES)
    )
    """How often the library is checked."""
    sync_branches: bool = Field(default=False)
    """Re-sync every branch version at each check."""


class SetAutoSyncCommand(AutoSyncIn):
    """Turn a library's scheduled check on, or change it; it runs at the next tick."""

    library: str = Field(min_length=1)
    """`/owner/repo`, any letter case."""


class GetAutoSyncQuery(Dto):
    """Read a library's scheduled check."""

    library: str = Field(min_length=1)
    """`/owner/repo`, any letter case."""


class DisableAutoSyncCommand(Dto):
    """Turn a library's scheduled check off; its versions stay as they are."""

    library: str = Field(min_length=1)
    """`/owner/repo`, any letter case."""


class AutoSyncOut(Dto):
    """A library's scheduled check, and how the last one went."""

    library: str
    """The library ID, `/owner/repo`."""
    enabled: bool
    """False when the library is never checked on its own."""
    tag_pattern: str | None
    """The glob over tag names whose matching tags become `auto` versions; null imports no tag."""
    keep_last: int
    """How many `auto` versions are kept, the newest."""
    interval_minutes: int
    """How often the library is checked."""
    sync_branches: bool
    """Whether every branch version is re-synced at each check."""
    checked_at: datetime | None
    """When the last check ended."""
    next_check_at: datetime | None
    """When the library is due again; null while enabled: at the next tick."""
    last_error: str | None
    """What the last check could not do, for people."""

    @classmethod
    def from_model(cls, auto_sync: AutoSync) -> Self:
        """Map a domain value (an enabled check).

        Args:
            auto_sync: The library's schedule.

        Returns:
            The schedule at the boundary.
        """
        return cls(
            library=auto_sync.library,
            enabled=True,
            tag_pattern=auto_sync.tag_pattern,
            keep_last=auto_sync.keep_last,
            interval_minutes=auto_sync.interval_minutes,
            sync_branches=auto_sync.sync_branches,
            checked_at=auto_sync.checked_at,
            next_check_at=auto_sync.next_check_at,
            last_error=auto_sync.last_error,
        )

    @classmethod
    def disabled(cls, library: str) -> Self:
        """Describe a library that is never checked on its own.

        Args:
            library: The library ID.

        Returns:
            A disabled schedule with the default settings.
        """
        return cls.from_model(AutoSync(library=library)).model_copy(
            update={"enabled": False, "next_check_at": None}
        )


class ScheduledChecks(Dto):
    """What one tick of the schedule did."""

    checked: list[str]
    """The libraries that were due and were checked."""
    imports: list[str]
    """IDs of the `auto` import jobs queued."""
    removed: list[str]
    """The `auto` versions removed, `/owner/repo/ref`."""


class LibrarySettingsIn(Dto):
    """A library's paths and tag rules, as a whole (what is left out is cleared), and chunking.

    Chunking left out (or null) keeps what is stored, so a client that edits only paths and tag
    rules never resets it.
    """

    include_paths: list[str] = Field(
        default_factory=list,
        description=AddLibraryCommand.model_fields["include_paths"].description,
    )
    """The paths to import; its schema description is ``AddLibraryCommand.include_paths``'."""
    exclude_paths: list[str] = Field(
        default_factory=list,
        description=AddLibraryCommand.model_fields["exclude_paths"].description,
    )
    """The paths to leave out; its schema description is ``AddLibraryCommand.exclude_paths``'."""
    tag_rules: list[TagRuleIn] = Field(
        default_factory=list,
        max_length=MAX_TAG_RULES,
        description=AddLibraryCommand.model_fields["tag_rules"].description,
    )
    """Tags for articles by path; its schema description is ``AddLibraryCommand.tag_rules``'."""
    chunking: ChunkingIn | None = Field(default=None)
    """Left out or null: the stored chunking is kept (unlike paths and tag rules)."""


class UpdateLibrarySettingsCommand(LibrarySettingsIn):
    """Replace a library's paths and tag rules and re-process every version with them."""

    library: str = Field(min_length=1, max_length=200)
    """`/owner/repo`, any case."""


class UpdatedLibrarySettings(Dto):
    """The settings as stored (normalized) and the job that brings every version in line."""

    library_id: str
    """The library ID, `/owner/repo`."""
    include_paths: list[str]
    """The paths to import, as stored."""
    exclude_paths: list[str]
    """The paths to leave out, as stored."""
    tag_rules: list[TagRuleIn]
    """The tag rules, as stored (tags normalized, duplicates dropped)."""
    chunking: ChunkingIn
    """The chunking, as stored."""
    reprocess: SettingsChange | None
    """`paths`: the selection changed, every version is fetched again at its commit; `chunking`: the
    chunking changed (perhaps the tag rules too), every version is re-chunked and re-tagged from
    what is stored; `tags`: only tag rules changed, every version is re-tagged from what is
    stored; null: nothing changed and nothing is re-run, nothing is re-processed.
    """
    job_id: str | None
    """The job re-processing every version (`/jobs/{id}`); one already queued for the library is
    reused. Unchanged settings re-run the library's last re-processing job when it failed. Null
    when nothing is to do or the library has no versions yet.
    """
    versions: list[str]
    """The library's refs now, at the commits they serve: what the job re-processes (it reads the
    versions again when it runs). Listed also when a queued job is reused.
    """


class PathsChange(Dto):
    """A managed path list as stored and as declared."""

    before: list[str]
    """As stored."""
    after: list[str]
    """As declared, normalized."""


class TagRulesChange(Dto):
    """The managed tag rules as stored and as declared."""

    before: list[TagRuleIn]
    """As stored."""
    after: list[TagRuleIn]
    """As declared, normalized."""


class ChunkingChange(Dto):
    """The managed chunking as stored and as declared."""

    before: ChunkingIn
    """As stored."""
    after: ChunkingIn
    """As declared."""


class TextChange(Dto):
    """A managed title or description as stored and as declared."""

    before: str
    """As stored."""
    after: str
    """As declared, cleaned the way an edit by hand is."""


class AutoSyncChange(Dto):
    """The managed scheduled check as it is and as declared; null is off."""

    before: AutoSyncIn | None
    """As it is; null: off."""
    after: AutoSyncIn | None
    """As declared; null: off."""
