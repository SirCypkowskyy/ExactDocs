"""How far an external index's copy of a version drifted from the stored chunks (#352)."""

from dataclasses import dataclass
from enum import StrEnum


class IndexKind(StrEnum):
    """Which external index: the full-text one or the vector one."""

    SEARCH = "search"
    """``EXACTDOCS_SEARCH_BACKEND``: full-text search."""
    VECTORS = "vectors"
    """``EXACTDOCS_VECTOR_BACKEND``: the embeddings of each space."""


class DriftKind(StrEnum):
    """How a version in the external index differs from the stored chunks."""

    MISSING = "missing"
    """Stored in the database, absent from the backend (lost, or never written)."""
    INCOMPLETE = "incomplete"
    """The backend holds fewer entries than the database has chunks (or vectors) for it."""
    ORPHANED = "orphaned"
    """The backend holds a version the database no longer has (a removal it never got)."""


@dataclass(frozen=True, slots=True, kw_only=True)
class VersionDrift:
    """One version whose external copy is not what the stored chunks say it should be."""

    kind: IndexKind
    """The index that drifted."""
    drift: DriftKind
    """How."""
    manifest_id: str
    """The version's manifest."""
    library: str
    """The library ID, lower case."""
    version_id: str | None
    """``<library>/<ref>``; ``None`` for an orphan the database no longer knows."""
    expected: int
    """Entries the stored chunks give it (0 for an orphan)."""
    held: int
    """Entries the backend holds for it."""
    space_id: int | None = None
    """The embedding space, for the vector index."""


@dataclass(frozen=True, slots=True, kw_only=True)
class IndexDrift:
    """What a check found: every version whose external copy drifted, and what it looked at."""

    versions: tuple[VersionDrift, ...]
    """The versions that drifted, by index then library and version."""
    checked: int
    """Versions (and spaces) compared."""
    kinds: tuple[IndexKind, ...]
    """The external indexes checked; empty when every index lives in the database."""

    @property
    def clean(self) -> bool:
        """Whether every external index holds exactly what the stored chunks give."""
        return not self.versions
