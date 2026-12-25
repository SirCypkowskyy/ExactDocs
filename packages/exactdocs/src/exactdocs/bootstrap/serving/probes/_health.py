"""What liveness answers to a trusted caller."""

from typing import Literal

from pydantic import BaseModel, ConfigDict

from exactdocs.retrieval.models import SearchEngine


class Health(BaseModel):
    """Liveness payload: the process answers. The database details are best effort."""

    model_config = ConfigDict(use_attribute_docstrings=True)

    status: Literal["ok"]
    """Always `ok`: an answer at all means the process is up."""
    version: str
    """The ExactDocs version serving."""
    database_reachable: bool
    """The database answered within the liveness budget; when false, the fields below are null."""
    schema_revision: str | None
    """Alembic revision the database is at; null before the first migration or when unknown."""
    search_index_format: int | None
    """Format the stored search index was built in; null when none is recorded or unknown."""
    reindex_required: bool | None
    """The index is in an older or unrecorded format: run `exactdocs reindex` (it keeps serving).
    Null when the database could not tell."""
    search_engine: SearchEngine | None
    """The search engine that answers: `fts5` (SQLite), `pg_search` (ParadeDB's BM25 on
    PostgreSQL), `postgres_fts` (PostgreSQL full-text search, without `pg_search`) or `external`
    (the backend `search_backend` names). Null when the database could not tell."""
    vector_store_missing: str | None = None
    """The database extension the vector store needs and cannot load here: `vector` (pgvector)
    on PostgreSQL, `sqlite-vec` on SQLite. Hybrid modes answer with BM25 until it is installed.
    Null when it loads, or when no embedding model is configured (it is not checked then)."""
    search_backend: str | None = None
    """Where full-text search runs: `database`, or the external backend
    `EXACTDOCS_SEARCH_BACKEND` names. Null when the database could not tell."""
    vector_backend: str | None = None
    """Where vector searches run: `database`, or the external backend `EXACTDOCS_VECTOR_BACKEND`
    names. Null when the database could not tell."""
    index_versions_missing: int | None = None
    """Versions an external backend lacks, holds in part, or still holds after their removal, as
    the last comparison with the database found (at start, then every few minutes):
    `exactdocs index check` names them, `exactdocs index rebuild` writes them again. Null with no
    external backend, or before the first comparison ends. Drift never makes `/readyz` fail: a
    lost version must not take the whole instance out of rotation."""
