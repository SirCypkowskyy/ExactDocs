"""The completed move and any work still needed on the new instance."""

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True, kw_only=True)
class MoveSummary:
    """What ``move_to_postgres`` did."""

    source: Path
    """The SQLite database that was read (and left as it was)."""
    target: str
    """The PostgreSQL database, its password hidden."""
    schema_revision: str
    """The schema revision of both."""
    rows: Mapping[str, int]
    """Rows copied, by table."""
    vectors: int
    """Vectors copied into pgvector."""
    vectors_dropped: int
    """Vectors not copied: the database has no pgvector; their spaces were retired."""
    search_entries: int | None
    """Chunks the rebuilt search index holds; ``None`` when the rebuild failed."""
    search_error: str | None
    """Why the search index could not be rebuilt: ``exactdocs reindex`` must run."""
    key_source: str
    """Where the secret key the PostgreSQL instance must use comes from."""
    previous_key_needed: bool
    """Some stored values open only with ``EXACTDOCS_SECRET_KEY_PREVIOUS``: keep it set too."""
