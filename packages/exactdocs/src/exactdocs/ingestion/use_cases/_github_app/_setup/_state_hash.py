"""How a creation's ``state`` is stored and found again."""

import hashlib


def state_hash(state: str) -> str:
    """Hash a ``state`` for storage; 256 random bits need no salt.

    Args:
        state: The value GitHub repeats.

    Returns:
        Its SHA-256, in hex.
    """
    return hashlib.sha256(state.encode()).hexdigest()
