"""Index contents and format, removals, rebuilds and the catalog status of manifests.

The index holds indexed manifests, entries and held versions. ``Removed`` counts deletions and
``RebuiltVersions`` records what a rebuild wrote. ``ManifestStatus`` gives the catalog status of
a manifest.
"""

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

from exactdocs.retrieval.models._index._chunks import ChunkId


@dataclass(frozen=True, slots=True, kw_only=True)
class IndexedManifest:
    """A catalog manifest that has chunk rows. Its ID is held by value."""

    manifest_id: str
    """The catalog's manifest ID."""
    version_id: str
    """`<library>/<ref>`, as in `chunk_id`"""
    library: str
    """The library ID, lower case."""
    indexed_at: datetime
    """When the manifest was indexed."""


@dataclass(frozen=True, slots=True, kw_only=True)
class SearchIndexState:
    """The format the stored search index was built in, against the one this build writes.

    A format names how entries are made from chunks (columns, tokenizer, ``identifier_tokens``).
    An index in an older format still answers, built the old way, until it is rebuilt. One in a
    newer format (written by a later release, before a downgrade) is left as it is.
    ``stored_format`` is ``None`` when no format is recorded; a rebuild records it.
    """

    stored_format: int | None
    """The format the stored index was built in; ``None`` if unknown."""
    current_format: int
    """The format this build writes."""
    engine: SearchEngine
    """The search engine that answers."""

    @property
    def needs_rebuild(self) -> bool:
        """Whether the index is older than this build writes, or its format is unknown."""
        return self.stored_format is None or self.stored_format < self.current_format


@dataclass(frozen=True, slots=True, kw_only=True)
class RebuiltIndex:
    """What a rebuild left: the format it is now in and how many chunks it holds."""

    format: int
    """The format the index was rebuilt in."""
    entries: int
    """Chunks the rebuilt index holds."""


class SearchEngine(StrEnum):
    """The engine that answers full-text searches (``/healthz`` reports it)."""

    FTS5 = "fts5"
    """SQLite: FTS5's BM25."""
    PG_SEARCH = "pg_search"
    """PostgreSQL with ParadeDB's `pg_search` extension: BM25."""
    POSTGRES_FTS = "postgres_fts"
    """PostgreSQL without `pg_search`: its full-text search, ranked with `ts_rank_cd`."""
    MEMORY = "memory"
    """The in-memory reference index (tests only)."""
    EXTERNAL = "external"
    """An external search backend (``EXACTDOCS_SEARCH_BACKEND``); ``/healthz`` names it."""


@dataclass(frozen=True, slots=True, kw_only=True)
class IndexEntry:
    """One chunk of one version, as an external index holds it (derived from the stored chunks).

    Entries are per version, never shared: the same blob in two versions is two entries, so a
    search scoped to a version can only ever return that version's chunks (version isolation).
    """

    manifest_id: str
    """The version's manifest: the key every search, put and delete is scoped by."""
    library: str
    """The library ID, lower case."""
    version_id: str
    """``<library>/<ref>``."""
    chunk_id: ChunkId
    """The chunk's ID in the version; unique within the manifest."""
    article_path: str
    """The article's path in the version."""
    heading_path: tuple[str, ...]
    """The chunk's heading and every heading above it."""
    content: str
    """The chunk's text, verbatim."""
    tags: tuple[str, ...]
    """The article's tags; a search's tag filter is applied to them before ranking."""
    vector: tuple[float, ...] | None = None
    """The chunk's vector in the space it is put in (vector backends); ``None`` for search."""


@dataclass(frozen=True, slots=True, kw_only=True)
class HeldVersion:
    """A version an external index holds entries of, and how many."""

    manifest_id: str
    """The version's manifest."""
    library: str
    """The library ID, lower case."""
    entries: int
    """How many entries the backend holds for it."""


@dataclass(frozen=True, slots=True, kw_only=True)
class Removed:
    """What a discard or collection deleted."""

    manifests: int
    """Manifests whose chunk rows were deleted."""
    chunk_sets: int
    """Chunk sets deleted because no manifest used them any more."""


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
