"""Constants without a `Final[...]` type, checked as a `constants.py`."""

from typing import Final

PAGE_SIZE = 20
"""Items per page."""
TIMEOUT: float = 2.5
"""Seconds to wait."""
RETRIES: Final = 3
"""`Final` without the type."""
LOW = HIGH = 1
"""Chained."""
if LOW:
    BRANCHED: int = 3
    """In a module-level if block."""
