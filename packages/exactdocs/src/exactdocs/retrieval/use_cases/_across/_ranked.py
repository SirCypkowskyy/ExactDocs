"""A chunk a search across libraries keeps, before its row is read."""

from dataclasses import dataclass

from exactdocs.retrieval.models import ChunkId, SearchHit


@dataclass(frozen=True, slots=True, kw_only=True)
class Ranked:
    """A chunk a search across libraries keeps, before its row is read."""

    manifest_id: str
    """The manifest (so the library version) it was found in."""
    chunk_id: ChunkId
    """The chunk."""
    score: float
    """Its score in the mode that answered."""
    bm25_rank: int | None = None
    """Its 1-based rank in the BM25 ranking, if it is there."""
    vector_rank: int | None = None
    """Its 1-based rank in the vector ranking, if it is there."""
    hit: SearchHit | None = None
    """BM25's hit, with its marked snippet; ``None`` when only the vectors found it."""
