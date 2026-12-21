"""The vectors ``HashEmbeddings`` makes from a text's hash or its terms."""

import hashlib

from exactdocs.retrieval.constants._indexes import TERM_HASH_BIAS, TERM_HASH_STOP_WORDS
from exactdocs.retrieval.models import identifier_tokens


def hash_vector(text: str, size: int) -> tuple[float, ...]:
    """Make a non-zero vector from a text's SHA-256.

    Args:
        text: The text.
        size: The dimensions.

    Returns:
        The vector.
    """
    digest = hashlib.sha256(text.encode()).digest()
    return tuple(1.0 + digest[i % len(digest)] / 255 for i in range(size))


def term_vector(text: str, size: int) -> tuple[float, ...]:
    """Count the text's terms, each in the dimension its hash picks (a hashed bag of words).

    Args:
        text: The text.
        size: The dimensions; the first holds ``TERM_HASH_BIAS``, so no vector is all zeros.

    Returns:
        The vector.
    """
    values = [0.0] * size
    values[0] = TERM_HASH_BIAS
    for term in identifier_tokens(text).split():
        if term not in TERM_HASH_STOP_WORDS:
            digest = hashlib.blake2b(term.encode(), digest_size=8).digest()
            values[1 + int.from_bytes(digest) % (size - 1)] += 1.0
    return tuple(values)
