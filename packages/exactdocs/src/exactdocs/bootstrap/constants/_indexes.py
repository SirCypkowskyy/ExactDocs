"""Search and vector indexes: the external backends (#352) and their drift checks.

Also the catalog manifest states as retrieval reads them.
"""

from collections.abc import Mapping
from types import MappingProxyType
from typing import Final

from exactdocs.bootstrap.indexes.kinds import IndexBackendKind
from exactdocs.catalog.errors import ManifestState
from exactdocs.retrieval.models import ManifestStatus

DATABASE_BACKEND: Final[str] = "database"
"""``EXACTDOCS_SEARCH_BACKEND`` / ``EXACTDOCS_VECTOR_BACKEND`` for ExactDocs' own database (the
default): SQLite FTS5 and sqlite-vec, or PostgreSQL full-text search, pg_search and pgvector."""
INDEX_BACKENDS: Final[Mapping[str, IndexBackendKind]] = MappingProxyType(
    {
        "memory": IndexBackendKind(
            name="memory",
            module="exactdocs.retrieval.adapters.driven.memory_index",
            search="search_backend",
            vectors="vector_backend",
            production=False,
        ),
        "azure_search": IndexBackendKind(
            name="azure_search",
            module="exactdocs.retrieval.adapters.driven.azure_search_index",
            search="search_backend",
            vectors="vector_backend",
            extra="azure-search",
            # `azure` is a namespace shared with the `ai` extra's azure-identity (sync): only
            # this module imports the search SDK.
            packages=("azure.search",),
            outbound=True,
        ),
        "chroma": IndexBackendKind(
            name="chroma",
            module="exactdocs.retrieval.adapters.driven.chroma_index",
            search=None,
            vectors="vector_backend",
            extra="chroma",
            packages=("chromadb",),
            outbound=True,
        ),
        "duckdb": IndexBackendKind(
            name="duckdb",
            module="exactdocs.retrieval.adapters.driven.duckdb_index",
            search="search_backend",
            vectors="vector_backend",
            extra="duckdb",
            packages=("duckdb", "duckdb_extension_fts"),
        ),
        "elasticsearch": IndexBackendKind(
            name="elasticsearch",
            module="exactdocs.retrieval.adapters.driven.elasticsearch_index",
            search="search_backend",
            vectors="vector_backend",
            extra="elasticsearch",
            packages=("elasticsearch", "elastic_transport"),
            outbound=True,
        ),
        "lancedb": IndexBackendKind(
            name="lancedb",
            module="exactdocs.retrieval.adapters.driven.lancedb_index",
            search="search_backend",
            vectors="vector_backend",
            extra="lancedb",
            packages=("lancedb", "pyarrow"),
        ),
        "libsql": IndexBackendKind(
            name="libsql",
            module="exactdocs.retrieval.adapters.driven.libsql_index",
            search="search_backend",
            vectors="vector_backend",
            extra="libsql",
            packages=("libsql",),
            outbound=True,
        ),
        "milvus": IndexBackendKind(
            name="milvus",
            module="exactdocs.retrieval.adapters.driven.milvus_index",
            search=None,
            vectors="vector_backend",
            extra="milvus",
            packages=("pymilvus", "milvus_lite"),
            outbound=True,
        ),
        "mongodb": IndexBackendKind(
            name="mongodb",
            module="exactdocs.retrieval.adapters.driven.mongodb_index",
            search="search_backend",
            vectors="vector_backend",
            extra="mongodb",
            packages=("pymongo", "bson", "gridfs"),
            outbound=True,
        ),
        "opensearch": IndexBackendKind(
            name="opensearch",
            module="exactdocs.retrieval.adapters.driven.opensearch_index",
            search="search_backend",
            vectors="vector_backend",
            extra="opensearch",
            packages=("opensearchpy",),
            outbound=True,
        ),
        "pinecone": IndexBackendKind(
            name="pinecone",
            module="exactdocs.retrieval.adapters.driven.pinecone_index",
            search=None,
            vectors="vector_backend",
            extra="pinecone",
            packages=("pinecone",),
            outbound=True,
        ),
        "qdrant": IndexBackendKind(
            name="qdrant",
            module="exactdocs.retrieval.adapters.driven.qdrant_index",
            search=None,
            vectors="vector_backend",
            extra="qdrant",
            packages=("qdrant_client",),
            outbound=True,
        ),
        "redis": IndexBackendKind(
            name="redis",
            module="exactdocs.retrieval.adapters.driven.redis_index",
            search="search_backend",
            vectors="vector_backend",
            extra="redis",
            packages=("redis",),
            outbound=True,
        ),
        "weaviate": IndexBackendKind(
            name="weaviate",
            module="exactdocs.retrieval.adapters.driven.weaviate_index",
            search="search_backend",
            vectors="vector_backend",
            extra="weaviate",
            packages=("weaviate",),
            outbound=True,
        ),
    }
)
"""The external index backends, by name. Adding one is one adapter module in
``retrieval/adapters/driven``, its optional extra in ``pyproject.toml``, one entry here, and its
case in the shared contract suites (``tests/fixtures/index_backends.py``)."""
INDEX_BACKEND_SECRET_SUFFIXES: Final[tuple[str, ...]] = (
    "api_key",
    "apikey",
    "key",
    "password",
    "secret",
    "token",
    "credentials",
)
"""``[index_backends.<name>]`` options the TOML file may not hold: secrets come from the
environment (``EXACTDOCS_INDEX_BACKENDS__<NAME>__<OPTION>``) or an option ending in ``_file``."""
INDEX_DRIFT_CHECK_SECONDS: Final[float] = 300.0
"""How often a server compares its external indexes with the database (first at start);
``/healthz`` reports what the last check found."""
INDEX_DRIFT_LOGGED: Final[int] = 10
"""Drifted versions a check names in the log; the rest are counted."""
STATUSES: Final[dict[ManifestState, ManifestStatus]] = {
    ManifestState.PENDING: ManifestStatus.PENDING,
    ManifestState.ACTIVE: ManifestStatus.ACTIVE,
    ManifestState.SUPERSEDED: ManifestStatus.SUPERSEDED,
}
"""Retrieval's status of each catalog manifest state.

Explicit, so a state the catalog adds later cannot crash retrieval: it maps to ``OTHER`` (kept).
"""
