"""How a vector is written to its BLOB and read back."""

import struct
from collections.abc import Sequence


def pack(vector: Sequence[float]) -> bytes:
    """Encode a vector as sqlite-vec reads a BLOB: little-endian float32.

    Args:
        vector: The checked values.

    Returns:
        The BLOB.
    """
    return struct.pack(f"<{len(vector)}f", *vector)


def unpack(blob: bytes) -> tuple[float, ...]:
    """Decode a stored vector BLOB: what ``pack`` wrote (a move to PostgreSQL reads it, #698).

    Args:
        blob: Little-endian float32 values.

    Returns:
        The values, each exactly the float32 that was stored.

    Raises:
        ValueError: The BLOB's length is not a whole number of float32 values.
    """
    if len(blob) % 4:
        message = f"a stored vector of {len(blob)} bytes is not float32 values"
        raise ValueError(message)
    return struct.unpack(f"<{len(blob) // 4}f", blob)
