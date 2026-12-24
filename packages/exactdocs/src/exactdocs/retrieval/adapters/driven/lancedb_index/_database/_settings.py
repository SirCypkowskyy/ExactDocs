"""The ``[index_backends.lancedb]`` options, once checked."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

from exactdocs.retrieval.constants._embedded import (
    LANCEDB_DEFAULT_PREFIX,
    LANCEDB_LOCK_TIMEOUT_SECONDS,
    LANCEDB_READ_CONSISTENCY_SECONDS,
    LANCEDB_SEARCH_TABLE,
    LANCEDB_SPACE_TABLE,
)
from exactdocs.retrieval.models import EmbeddingSpaceId


@dataclass(frozen=True, slots=True, kw_only=True)
class LanceDBSettings:
    """The ``[index_backends.lancedb]`` options, checked."""

    uri: str
    """The database: a local directory or an object-store URI (``s3://bucket/path``...)."""
    local: Path | None
    """The directory, when ``uri`` is local (it holds the write lock); ``None`` for an object
    store."""
    prefix: str = LANCEDB_DEFAULT_PREFIX
    """The tables' name prefix, so several instances can share one database."""
    storage_options: Mapping[str, str] = field(default_factory=dict)
    """LanceDB's storage options (region, endpoint...), never credentials."""
    single_writer: bool = False
    """The operator states that one process writes ``uri`` (required for an object store)."""
    read_consistency: float = LANCEDB_READ_CONSISTENCY_SECONDS
    """Seconds a read may lag behind another process's writes."""
    lock_timeout: float = LANCEDB_LOCK_TIMEOUT_SECONDS
    """Seconds a write waits for another process's write to end."""

    @property
    def search_table(self) -> str:
        """The search index's table."""
        return LANCEDB_SEARCH_TABLE.format(prefix=self.prefix)

    def space_table(self, space_id: EmbeddingSpaceId) -> str:
        """Name an embedding space's table.

        Args:
            space_id: The space.

        Returns:
            The table's name.
        """
        return LANCEDB_SPACE_TABLE.format(prefix=self.prefix, space=int(space_id))

    @property
    def space_tables(self) -> str:
        """The name every space table starts with."""
        return LANCEDB_SPACE_TABLE.format(prefix=self.prefix, space="")
