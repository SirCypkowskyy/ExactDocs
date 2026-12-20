"""Use-case values for any external index backend (#352), and the in-memory backend's name."""

from typing import Final

EXTERNAL_WRITE_ATTEMPTS: Final[int] = 4
"""Tries of one write to an external index backend that did not answer, inside the job's step;
then the job fails, naming the backend, and nothing is lost: the database still holds it."""
EXTERNAL_WRITE_RETRY_SECONDS: Final[float] = 1.0
"""The first wait before a write to an external backend is tried again; it doubles each time."""
EXTERNAL_PAGE: Final[int] = 500
"""Chunks read from the database and written to an external backend per call."""
EXTERNAL_INDEX_FORMAT: Final[int] = 1
"""The format an external search index reports: its entries are rebuilt by
``exactdocs index rebuild``, never by ``exactdocs reindex``."""
EXTERNAL_HIT_MARGIN: Final[int] = 10
"""Hits asked from an external backend beyond the limit, so the ones the database no longer has
(a removal the backend has not caught up with) can be dropped without a short page."""
MEMORY_BACKEND: Final[str] = "memory"
"""The registered name of the in-process reference index backend (tests only)."""
