"""A chunk's point in Qdrant: its ID, and its words as a sparse vector."""

import hashlib
import uuid
from collections import Counter
from collections.abc import Collection, Sequence

from qdrant_client import models

from exactdocs.retrieval.constants._vector_databases import (
    QDRANT_BM25_AVERAGE_WORDS,
    QDRANT_BM25_B,
    QDRANT_BM25_K1,
    QDRANT_HEADING_WEIGHT,
    QDRANT_POINT_NAMESPACE,
)
from exactdocs.retrieval.models import identifier_tokens


def point_id(manifest_id: str, chunk_id: str) -> str:
    """Return the ID of a chunk's point in a version: the same every time it is written.

    Args:
        manifest_id: The version's manifest.
        chunk_id: The chunk.

    Returns:
        A UUID (v5), as Qdrant takes point IDs.
    """
    return str(uuid.uuid5(QDRANT_POINT_NAMESPACE, f"{manifest_id}\n{chunk_id}"))


def _term_index(term: str) -> int:
    """Map a term to its dimension in the sparse vectors (a stable 32-bit hash).

    Args:
        term: One of ``identifier_tokens``.

    Returns:
        The dimension.
    """
    return int.from_bytes(hashlib.blake2b(term.encode(), digest_size=4).digest(), "big")


def words_vector(heading_path: Sequence[str], content: str) -> models.SparseVector:
    """Weigh a chunk's words as BM25 does, before IDF (Qdrant's ``idf`` modifier adds that).

    The words are ``identifier_tokens``, as every search index of ExactDocs splits them; a word
    of the headings counts ``QDRANT_HEADING_WEIGHT`` times.

    Args:
        heading_path: The chunk's headings.
        content: The chunk's text.

    Returns:
        The sparse vector; empty for a chunk without words.
    """
    counts = Counter(identifier_tokens(content).split())
    for term in identifier_tokens(" ".join(heading_path)).split():
        counts[term] += QDRANT_HEADING_WEIGHT
    length = sum(counts.values())
    norm = QDRANT_BM25_K1 * (1 - QDRANT_BM25_B + QDRANT_BM25_B * length / QDRANT_BM25_AVERAGE_WORDS)
    weights: dict[int, float] = {}
    for term, count in counts.items():
        index = _term_index(term)
        weights[index] = weights.get(index, 0.0) + count * (QDRANT_BM25_K1 + 1) / (count + norm)
    return models.SparseVector(indices=list(weights), values=list(weights.values()))


def query_words(terms: Collection[str]) -> models.SparseVector:
    """Make the sparse vector of a query: each term once.

    Args:
        terms: The query's terms.

    Returns:
        The sparse vector.
    """
    indices = list(dict.fromkeys(_term_index(t) for t in terms))
    return models.SparseVector(indices=indices, values=[1.0] * len(indices))
