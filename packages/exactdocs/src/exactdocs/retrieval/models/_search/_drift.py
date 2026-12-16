"""What removing chunks, and checking or rebuilding the external indexes, found or did."""

from dataclasses import dataclass
from enum import StrEnum


@dataclass(frozen=True, slots=True, kw_only=True)
class Removed:
    """What a discard or collection deleted."""

    manifests: int
    """Manifests whose chunk rows were deleted."""
    chunk_sets: int
    """Chunk sets deleted because no manifest used them any more."""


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


@dataclass(frozen=True, slots=True, kw_only=True)
class RebuiltVersions:
    """What a rebuild of the external indexes wrote."""

    versions: int
    """Versions written."""
    search_entries: int
    """Entries written to the search backend."""
    vector_entries: int
    """Entries written to the vector backend (every live space)."""
    orphans: int
    """Versions deleted from a backend because the database no longer has them."""


class ManifestStatus(StrEnum):
    """What the catalog says about a manifest ID; an unknown ID is absent from its answer."""

    PENDING = "pending"
    ACTIVE = "active"
    SUPERSEDED = "superseded"
    OTHER = "other"  # a state this domain does not know; never remove such a manifest
