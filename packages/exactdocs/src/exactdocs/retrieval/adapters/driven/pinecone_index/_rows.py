"""What Pinecone stores for a chunk: its ID, unit vector and sparse vector."""

import hashlib
import math
from collections import Counter
from collections.abc import Mapping, Sequence
from urllib.parse import quote, unquote

from exactdocs.retrieval.constants._vector_databases import (
    PINECONE_HEADING_WEIGHT,
    PINECONE_ID_SEPARATOR,
    PINECONE_SPARSE_TERMS,
)
from exactdocs.retrieval.models import ChunkId, EmbeddingSpaceId, IndexEntry, identifier_tokens

type Sparse = dict[str, list[int] | list[float]]


def record_id(manifest_id: str, space_id: EmbeddingSpaceId, chunk_id: str) -> str:
    """Return the ID of a chunk's vector in a space.

    Args:
        manifest_id: The version.
        space_id: The space.
        chunk_id: The chunk.

    Returns:
        ``<manifest>#<space>#<chunk>``, each part percent-quoted (ASCII, no ``#`` inside).
    """
    parts = (quote(manifest_id, safe=""), str(space_id), quote(chunk_id, safe=""))
    return PINECONE_ID_SEPARATOR.join(parts)


def version_prefix(manifest_id: str) -> str:
    """Return the prefix every vector ID of a version starts with (whatever the space).

    Args:
        manifest_id: The version.

    Returns:
        The quoted manifest ID and the separator.
    """
    return quote(manifest_id, safe="") + PINECONE_ID_SEPARATOR


def parse_record_id(vector_id: str) -> tuple[str, int, ChunkId] | None:
    """Split a vector ID into its version, space and chunk.

    Args:
        vector_id: An ID ``record_id`` made.

    Returns:
        The manifest ID, space ID and chunk ID; ``None`` for an ID of another shape.
    """
    match vector_id.split(PINECONE_ID_SEPARATOR):
        case [manifest, space, chunk] if space.isdigit():
            return unquote(manifest), int(space), ChunkId(unquote(chunk))
        case _:
            return None


def unit_vector(vector: Sequence[float], dimensions: int) -> list[float]:
    """Scale a vector to unit length and pad it with zeros to the index's dimension.

    Unit vectors make a ``dotproduct`` index rank by cosine as a ``cosine`` index does, and the
    zeros change neither the norm nor any dot product.

    Args:
        vector: The vector (finite, not all zeros).
        dimensions: The index's dimension, at least the vector's length.

    Returns:
        The values Pinecone is sent.
    """
    norm = math.sqrt(math.fsum(v * v for v in vector)) or 1.0
    return [v / norm for v in vector] + [0.0] * (dimensions - len(vector))


def _term_index(term: str) -> int:
    """Return the sparse dimension a term is counted in (a stable 32-bit hash).

    Args:
        term: A term, as ``identifier_tokens`` writes it.

    Returns:
        The index, 0 to 2**32 - 1.
    """
    return int.from_bytes(hashlib.blake2b(term.encode(), digest_size=4).digest(), "big")


def sparse_vector(weights: Mapping[str, float], scale: float = 1.0) -> Sparse | None:
    """Make a unit-length sparse vector of term weights, times ``scale``.

    Args:
        weights: Each term's weight (positive).
        scale: What the unit vector is multiplied by (the sparse half's weight in a query).

    Returns:
        Pinecone's ``{"indices": [...], "values": [...]}``; ``None`` without terms.
    """
    summed: dict[int, float] = {}
    for term, weight in weights.items():
        slot = _term_index(term)
        summed[slot] = summed.get(slot, 0.0) + weight  # two terms in one slot add up
    norm = math.sqrt(math.fsum(w * w for w in summed.values()))
    if not norm:
        return None
    ordered = sorted(summed.items())
    return {"indices": [i for i, _ in ordered], "values": [w / norm * scale for _, w in ordered]}


def entry_terms(entry: IndexEntry) -> dict[str, float]:
    """Weigh the terms of a chunk for its sparse vector: ``1 + ln(count)``, headings counting more.

    The terms are those a query is matched by (``identifier_tokens``), so the query's terms find
    them; only the ``PINECONE_SPARSE_TERMS`` heaviest are kept.

    Args:
        entry: The chunk.

    Returns:
        Each term's weight.
    """
    counts = Counter(identifier_tokens(entry.content).split())
    for term in identifier_tokens(" ".join(entry.heading_path)).split():
        counts[term] += PINECONE_HEADING_WEIGHT
    heaviest = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))[:PINECONE_SPARSE_TERMS]
    return {term: 1.0 + math.log(count) for term, count in heaviest}
