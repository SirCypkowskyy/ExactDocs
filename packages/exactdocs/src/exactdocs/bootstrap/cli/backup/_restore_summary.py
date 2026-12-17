"""Migration and search status after restore."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True, kw_only=True)
class RestoreSummary:
    """What ``restore_backup`` did."""

    members: tuple[str, ...]
    """The files restored."""
    version: str
    """The ExactDocs version that made the backup."""
    schema_from: str
    """The schema revision in the backup."""
    schema_to: str | None
    """The schema revision after the migration (this build's head)."""
    reindex_required: bool
    """The search index was built in an older format: ``exactdocs reindex`` rebuilds it."""
