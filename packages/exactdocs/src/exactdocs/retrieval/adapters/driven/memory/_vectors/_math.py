"""How the reference vector index counts a chunk's characters and rounds a vector."""

import struct

from exactdocs.retrieval.models import Chunk


def chunk_characters(chunk: Chunk) -> int:
    """Count the characters of a chunk's text and heading path, as the estimate does.

    Args:
        chunk: The chunk.

    Returns:
        The characters.
    """
    return len(chunk.content) + sum(len(h) for h in chunk.heading_path)


def float32(vector: tuple[float, ...]) -> tuple[float, ...]:
    """Round to 32-bit floats, as the stores keep vectors.

    Args:
        vector: The values.

    Returns:
        The values a store would read back.
    """
    return struct.unpack(f"<{len(vector)}f", struct.pack(f"<{len(vector)}f", *vector))
