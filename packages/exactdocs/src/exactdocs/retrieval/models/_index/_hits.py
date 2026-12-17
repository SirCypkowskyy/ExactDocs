"""What an index search finds: hits, vector neighbours and natively reranked answers."""

from dataclasses import dataclass

from exactdocs.retrieval.models._index._chunks import ChunkId


@dataclass(frozen=True, slots=True, kw_only=True)
class SearchHit:
    """One chunk a search found: higher ``score`` is better, scores only compare within a search."""

    chunk_id: ChunkId
    """The chunk found."""
    score: float
    """Higher is better; only comparable within one search."""
    snippet: str
    """Verbatim text of the chunk (no marker added), possibly cut at either end."""
    highlights: tuple[tuple[int, int], ...]
    """[start, end) offsets into ``snippet``, in order."""
    justification: str | None = None
    """Why the agentic explorer picked the chunk, in its own words; ``None`` for other modes."""
    explored_path: tuple[str, ...] = ()
    """The read calls the agentic explorer made up to the one that reached this chunk's article,
    in order (``search_docs(...)``, ``article_outline(guide/auth.md)``); empty for other modes."""
    bm25_rank: int | None = None
    """Its 1-based rank in the search's BM25 ranking, when the search ranked it with BM25."""
    vector_rank: int | None = None
    """Its 1-based rank in the search's vector ranking, when the search ranked it by vectors."""


@dataclass(frozen=True, slots=True, kw_only=True)
class ManifestHit:
    """A hit of a search over several manifests: which manifest (so which library) it came from."""

    manifest_id: str
    """The manifest the hit came from."""
    hit: SearchHit
    """The hit."""


@dataclass(frozen=True, slots=True, kw_only=True)
class BackendHit:
    """A chunk an external backend ranked: higher ``score`` is better, within one search."""

    manifest_id: str
    """The manifest (version) the chunk is in."""
    chunk_id: ChunkId
    """The chunk."""
    score: float
    """Higher is better; only comparable within one search."""


@dataclass(frozen=True, slots=True, kw_only=True)
class NativeRanking:
    """A hybrid answer an external backend reranked with its own ranker (``NativeRerank``)."""

    hits: tuple[BackendHit, ...]
    """The hits, best first: the reranked ones (scored by the backend's ranker), then the rest
    in the hybrid order."""
    reranked: int
    """How many of the first ``hits`` the backend's ranker reordered; 0 when it could not rerank
    this time (the hits then keep the hybrid order)."""


@dataclass(frozen=True, slots=True, kw_only=True)
class BackendNeighbour:
    """A chunk an external vector backend found near a query vector."""

    manifest_id: str
    """The manifest (version) the chunk is in."""
    chunk_id: ChunkId
    """The chunk."""
    distance: float
    """Cosine distance, 0 to 2: smaller is nearer, never below 0."""


@dataclass(frozen=True, slots=True, kw_only=True)
class VectorHit:
    """A chunk of the searched manifest and how far its vector is from the query's."""

    chunk_id: ChunkId
    """The chunk, as the manifest names it."""
    distance: float
    """The space's metric (cosine distance, 0 to 2): smaller is nearer, never below 0."""
