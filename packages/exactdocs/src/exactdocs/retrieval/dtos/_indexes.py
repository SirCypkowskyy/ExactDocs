"""The search index's format, the vector store, and checking and rebuilding external indexes."""

from collections.abc import Sequence
from typing import Self

from pydantic import Field

from exactdocs.retrieval.dtos._base import Dto
from exactdocs.retrieval.kinds import VectorStoreRequirement
from exactdocs.retrieval.models import (
    DriftKind,
    IndexDrift,
    IndexKind,
    RebuiltIndex,
    RebuiltVersions,
    SearchEngine,
    SearchIndexState,
    VersionDrift,
)
from exactdocs_kernel import MAX_NAME


class SearchIndexStateOut(Dto):
    """The stored search index's format, and whether a rebuild would change it."""

    stored_format: int | None
    """The format the stored index was built in; null when none is recorded."""
    current_format: int
    """The format this build of ExactDocs writes."""
    needs_rebuild: bool
    """True when the stored format is older than the current one, or unknown."""
    engine: SearchEngine
    """The search engine that answers: `fts5` (SQLite), `postgres_fts` (PostgreSQL full-text search)
    or `pg_search` (ParadeDB's BM25 on PostgreSQL); `memory` only in tests."""

    @classmethod
    def from_model(cls, state: SearchIndexState) -> Self:
        """Map the domain value object.

        Args:
            state: The index's state.

        Returns:
            The DTO.
        """
        return cls(
            stored_format=state.stored_format,
            current_format=state.current_format,
            needs_rebuild=state.needs_rebuild,
            engine=state.engine,
        )


class VectorStoreStateOut(Dto):
    """Whether the vector store can search here, checked only once an embedding model is set."""

    requirement: VectorStoreRequirement | None
    """What the store needs to search: `sqlite-vec`, `libSQL vectors`, `vector` (pgvector) or
    `memory`; null when the instance has no vector store."""
    available: bool | None
    """It can search; null when no embedding model is configured (nothing is loaded then)."""

    @property
    def missing(self) -> VectorStoreRequirement | None:
        """Name what the store needs and cannot load, or ``None`` when nothing is missing.

        Returns:
            ``requirement`` when the store was checked and cannot search.
        """
        return self.requirement if self.available is False else None


class RebuiltIndexOut(Dto):
    """The format the search index was rebuilt in and how many chunks it holds."""

    format: int
    """The format the index was rebuilt in."""
    entries: int
    """Chunks the rebuilt index holds."""

    @classmethod
    def from_model(cls, rebuilt: RebuiltIndex) -> Self:
        """Map the domain value object.

        Args:
            rebuilt: What the rebuild left.

        Returns:
            The DTO.
        """
        return cls(format=rebuilt.format, entries=rebuilt.entries)


class ExternalIndexScope(Dto):
    """Which versions a check or a rebuild of the external indexes looks at (#352)."""

    library: str | None = Field(default=None, max_length=MAX_NAME)
    """Only this library (`/owner/repo`, any letter case); every library when omitted."""
    version: str | None = Field(default=None, min_length=1, max_length=MAX_NAME)
    """Only this version (a ref) of `library`, or of any library when `library` is omitted."""


class VersionDriftOut(Dto):
    """A version whose external copy is not what the stored chunks give."""

    index: IndexKind
    """`search` or `vectors`."""
    drift: DriftKind
    """`missing` (not in the backend), `incomplete` (fewer entries) or `orphaned` (only in the
    backend: the database no longer has the version)."""
    library: str
    """The library ID, lower case."""
    version_id: str | None
    """`<library>/<ref>`; null for an orphan."""
    manifest_id: str
    """The version's manifest."""
    expected: int
    """Entries the stored chunks give it."""
    held: int
    """Entries the backend holds."""
    space_id: int | None
    """The embedding space, for `vectors`."""

    @classmethod
    def from_model(cls, drift: VersionDrift) -> Self:
        """Map the domain value object.

        Args:
            drift: One drifted version.

        Returns:
            The DTO.
        """
        return cls(
            index=drift.kind,
            drift=drift.drift,
            library=drift.library,
            version_id=drift.version_id,
            manifest_id=drift.manifest_id,
            expected=drift.expected,
            held=drift.held,
            space_id=drift.space_id,
        )


class IndexDriftOut(Dto):
    """What a check of the external indexes found."""

    indexes: list[IndexKind]
    """The external indexes checked; empty when every index lives in the database."""
    checked: int
    """Versions compared (once per index, and per embedding space)."""
    versions: list[VersionDriftOut]
    """The versions that drifted; empty when the backends hold what the database gives."""

    @property
    def clean(self) -> bool:
        """Whether nothing drifted."""
        return not self.versions

    @classmethod
    def from_model(cls, drift: IndexDrift) -> Self:
        """Map the domain value object.

        Args:
            drift: What the check found.

        Returns:
            The DTO.
        """
        return cls(
            indexes=list(drift.kinds),
            checked=drift.checked,
            versions=[VersionDriftOut.from_model(v) for v in drift.versions],
        )


class RebuiltVersionsOut(Dto):
    """What a rebuild of the external indexes wrote."""

    indexes: list[IndexKind]
    """The external indexes rebuilt; empty when every index lives in the database."""
    versions: int
    """Versions written."""
    search_entries: int
    """Entries written to the search backend."""
    vector_entries: int
    """Entries written to the vector backend, over every embedding space in use."""
    orphans: int
    """Versions deleted from a backend because the database no longer has them."""

    @classmethod
    def from_model(cls, rebuilt: RebuiltVersions, indexes: Sequence[IndexKind]) -> Self:
        """Map the domain value object.

        Args:
            rebuilt: What the rebuild wrote.
            indexes: The external indexes it wrote to.

        Returns:
            The DTO.
        """
        return cls(
            indexes=list(indexes),
            versions=rebuilt.versions,
            search_entries=rebuilt.search_entries,
            vector_entries=rebuilt.vector_entries,
            orphans=rebuilt.orphans,
        )
