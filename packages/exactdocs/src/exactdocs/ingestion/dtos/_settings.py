"""Library settings: tag rules, chunking, paths and the auto-sync schedule."""

from datetime import datetime
from typing import Annotated, Literal, Self

from pydantic import Field

from exactdocs.ingestion.constants._chunker import (
    DEFAULT_CHUNKER,
    DEFAULT_MAX_CHARS,
    DEFAULT_SPLIT_LEVEL,
    MAX_CHUNK_CHARS,
    MAX_HEADING_LEVEL,
)
from exactdocs.ingestion.constants._dtos import (
    _EXCLUDE_PATHS_DESCRIPTION,
    _INCLUDE_PATHS_DESCRIPTION,
    _TAG_RULES_DESCRIPTION,
)
from exactdocs.ingestion.constants._jobs import (
    DEFAULT_INTERVAL_MINUTES,
    DEFAULT_KEEP_LAST,
    MAX_INTERVAL_MINUTES,
    MAX_KEEP_LAST,
    MAX_TAG_PATTERN,
    MIN_INTERVAL_MINUTES,
)
from exactdocs.ingestion.constants._models import MAX_TAG_RULES
from exactdocs.ingestion.dtos._base import Dto
from exactdocs.ingestion.models import (
    AutoSync,
    ChunkingConfig,
    SettingsChange,
)


class TagRuleIn(Dto):
    """Articles whose path matches `pattern` (a glob like `docs/api/**`) get `tag`."""

    pattern: str = Field(min_length=1, max_length=256)
    """Glob over article paths, e.g. `docs/api/**`."""
    tag: str = Field(min_length=1, max_length=200)
    """The tag a matching article gets; normalized like every tag (lower-case, trimmed)."""


class ChunkingIn(Dto):
    """How a library's articles are cut into chunks (defaults: `#` to `###`, 4,000 characters)."""

    split_level: int = Field(default=DEFAULT_SPLIT_LEVEL, ge=1, le=MAX_HEADING_LEVEL)
    """The deepest heading that starts a chunk: 2 cuts at `#` and `##` only, 6 at every heading."""
    min_chars: int = Field(default=0, ge=0, le=MAX_CHUNK_CHARS)
    """A chunk shorter than this is merged with the next one (the last with the one before), within
    `max_chars`; the text before the first heading is never merged. At most 8,000 when sent: no
    chunk is longer.
    """
    max_chars: int | None = Field(default=DEFAULT_MAX_CHARS, ge=1, le=MAX_CHUNK_CHARS)
    """A chunk longer than this is cut again at its deeper headings; never inside a code block or
    table. Left out: 4,000; null: no bound. At least `min_chars`, and at most 8,000 when sent:
    whatever the settings, a section longer than 8,000 characters is split between its top-level
    blocks.
    """
    chunker: Literal["markdown"] = Field(default=DEFAULT_CHUNKER)
    """`markdown`: cuts at headings with markdown-it-py (the only one supported)."""

    @classmethod
    def of(cls, config: ChunkingConfig) -> Self:
        """Map the domain value object.

        Args:
            config: The library's chunking settings.

        Returns:
            The settings at the boundary.
        """
        return cls.model_validate(
            {
                "split_level": config.split_depth,
                "min_chars": config.min_chars,
                "max_chars": config.max_chars,
                "chunker": config.chunker,
            }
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
        description=_INCLUDE_PATHS_DESCRIPTION,
    )
    """The paths to import; its schema description is ``_INCLUDE_PATHS_DESCRIPTION``."""
    exclude_paths: list[str] = Field(
        default_factory=list,
        description=_EXCLUDE_PATHS_DESCRIPTION,
    )
    """The paths to leave out; its schema description is ``_EXCLUDE_PATHS_DESCRIPTION``."""
    tag_rules: list[TagRuleIn] = Field(
        default_factory=list,
        max_length=MAX_TAG_RULES,
        description=_TAG_RULES_DESCRIPTION,
    )
    """Tags for articles by path; its schema description is ``_TAG_RULES_DESCRIPTION``."""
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
