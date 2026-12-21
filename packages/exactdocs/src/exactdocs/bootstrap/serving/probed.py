"""What the liveness and readiness probes read of the instance they describe (#922).

``Container`` has each of these as a field, so ``build_probes`` takes it as it is. ``serving``
does not import the container: the container imports ``serving`` (the release check and the
usage meter), and the probes naming it back would make the two packages a loop.
"""

from typing import Protocol

from sqlalchemy.ext.asyncio import AsyncEngine

from exactdocs.bootstrap.indexes.backends import DriftWatch, IndexBackends
from exactdocs.retrieval import RetrievalModule


class ProbedInstance(Protocol):
    """The database, retrieval's index states and the external backends the probes report."""

    @property
    def engine(self) -> AsyncEngine:
        """The database: its file, its schema revision."""
        ...

    @property
    def retrieval(self) -> RetrievalModule:
        """Retrieval, which says what state the search index and the vector store are in."""
        ...

    @property
    def index_backends(self) -> IndexBackends:
        """The external search and vector backends, named in the liveness payload."""
        ...

    @property
    def drift(self) -> DriftWatch | None:
        """What the last drift check found; ``None`` when every index lives in the database."""
        ...
