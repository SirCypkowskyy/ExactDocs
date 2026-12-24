"""Retrieval's stores in SQL, with SQLAlchemy Core: SQLite, libSQL and PostgreSQL alike.

One package per topic, named as the driven ports are: chunks, modes, AI provider profiles, spending
and caches. ``_tables`` describes the schema that the Alembic revisions in ``exactdocs.bootstrap``
create.
"""

from exactdocs.retrieval.adapters.driven.sqlite._caches import (
    SqliteAgentAnswerCache,
    SqliteHypothesisCache,
)
from exactdocs.retrieval.adapters.driven.sqlite._chunks import SqliteChunkRepository
from exactdocs.retrieval.adapters.driven.sqlite._modes import (
    SqliteLibraryModes,
    SqliteModeSettings,
    SqliteRoleThinkingLevels,
)
from exactdocs.retrieval.adapters.driven.sqlite._profiles import SqliteProviderProfiles
from exactdocs.retrieval.adapters.driven.sqlite._spending import SqliteSpendLedger
from exactdocs.retrieval.adapters.driven.sqlite._tables import (
    ai_spend,
    chunk_set_rows,
    chunks,
    indexed_manifests,
    manifest_chunks,
)

__all__ = [
    "SqliteAgentAnswerCache",
    "SqliteChunkRepository",
    "SqliteHypothesisCache",
    "SqliteLibraryModes",
    "SqliteModeSettings",
    "SqliteProviderProfiles",
    "SqliteRoleThinkingLevels",
    "SqliteSpendLedger",
    "ai_spend",
    "chunk_set_rows",
    "chunks",
    "indexed_manifests",
    "manifest_chunks",
]
