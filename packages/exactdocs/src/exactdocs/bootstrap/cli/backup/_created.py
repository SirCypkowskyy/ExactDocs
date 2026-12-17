"""Archive contents reported after backup."""

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True, kw_only=True)
class BackupSummary:
    """What ``create_backup`` wrote."""

    path: Path
    """The archive."""
    schema_revision: str
    """Schema revision of the database in it."""
    members: tuple[str, ...]
    """The files it holds, manifest excluded."""
    size: int
    """Its size in bytes."""
