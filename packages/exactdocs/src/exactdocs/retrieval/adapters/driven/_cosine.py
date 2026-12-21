"""The cosine distance both reference vector indexes rank by: ``memory`` and ``memory_index``."""

import math


def cosine_distance(a: tuple[float, ...], b: tuple[float, ...]) -> float:
    """Return 1 minus the cosine of the angle between two non-zero vectors.

    Args:
        a: One vector.
        b: The other, of the same length.

    Returns:
        The distance, from 0 (same direction) to 2 (opposite).
    """
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    norms = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
    return max(0.0, 1 - dot / norms)  # rounding can put a vector's own distance below 0
