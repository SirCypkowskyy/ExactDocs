"""Constants of the Argon2id password hasher."""

from typing import Final

MAX_CONCURRENT_HASHES: Final[int] = 4
"""Password hashes computed at once; the rest wait, so sign-in attempts cannot exhaust memory."""
