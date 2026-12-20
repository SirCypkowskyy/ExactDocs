"""The vector store: embedding input, sqlite-vec and libSQL vector tables, pgvector."""

from typing import Final

EMBEDDING_INPUT_FORMAT: Final[int] = 1
"""What an embedding of a chunk is computed from: its article title and heading path, then its
text (docs/decisions/ai-retrieval/local-models.md, *Vector store*). A new format needs a new space.
"""
MAX_EMBEDDING_DIMENSIONS: Final[int] = 16_000
"""The most dimensions a space may have: pgvector's ``vector`` type stops there."""
MAX_FLOAT32: Final[float] = 3.4028234663852886e38
"""The largest value a vector may hold: stores keep vectors as 32-bit floats."""
SQLITE_VEC_MODULE: Final[str] = "sqlite_vec"
"""The Python package of sqlite-vec (``[ai]`` extra), imported only to find its extension."""
SQLITE_VEC_EXTENSION: Final[str] = "sqlite-vec"
"""What the SQLite vector store needs to search, as `/api/health` names it when it is missing."""
VECTOR_TABLE_PREFIX: Final[str] = "retrieval_vec_"
"""Each embedding space keeps its vectors in ``retrieval_vec_<space ID>``."""
VECTOR_MMAP_BYTES: Final[int] = 1 << 30
"""``PRAGMA mmap_size`` of a connection that searches vectors: reading 4 KB BLOBs through a map
instead of copying overflow pages cut the p95 of a 50,000-vector search by about a fifth (#242).
Address space, not memory: the pages are the OS page cache's."""
_LOADED: Final[str] = "exactdocs.sqlite_vec"
"""Key in a pooled connection's ``info``: sqlite-vec is loaded into it."""
_DIMENSIONS: Final[str] = "exactdocs.vector_dimensions"
"""Key in a pooled connection's ``info``: the dimensions of each space it searched."""
VECTOR_BATCH: Final[int] = 500
"""Vectors written, or chunk keys looked up, per statement (SQLite's bound-variable limit)."""
_VECTOR_JOIN: Final[str] = """
    FROM retrieval_manifest_chunks mc
    JOIN retrieval_chunks c
      ON c.blob_sha = mc.blob_sha AND c.config_hash = mc.config_hash AND c.position = mc.position
"""
"""A manifest's rows joined with their stored chunks (by the unique (blob, config, position))."""
_VECTOR_CREATE: Final[str] = (
    "CREATE TABLE {table} ("
    "chunk_key INTEGER PRIMARY KEY REFERENCES retrieval_chunks (id) ON DELETE CASCADE, "
    "embedding BLOB NOT NULL CHECK (length(embedding) = {size}))"
)
"""A space's vector table: one float32 BLOB of fixed size per ``retrieval_chunks`` row."""
_VECTOR_DROP: Final[str] = "DROP TABLE IF EXISTS {table}"
"""Drops a retired space's vectors."""
_VECTOR_UPSERT: Final[str] = (
    "INSERT INTO {table} (chunk_key, embedding) VALUES (:key, :embedding) "
    "ON CONFLICT (chunk_key) DO UPDATE SET embedding = excluded.embedding"
)
"""Stores or replaces one vector."""
_VECTOR_DELETE: Final[str] = "DELETE FROM {table} WHERE chunk_key IN :keys"
"""Deletes the vectors of some chunk rows (``keys`` expands)."""
_VECTOR_READ: Final[str] = "SELECT chunk_key, embedding FROM {table} WHERE chunk_key IN :keys"
"""Reads back the vectors of some chunk rows (``keys`` expands), for an external index."""
_PG_VECTOR_READ: Final[str] = (
    "SELECT chunk_key, CAST(embedding AS real[]) AS embedding FROM {table} WHERE chunk_key IN :keys"
)
"""``_VECTOR_READ`` on PostgreSQL: pgvector's ``vector`` read as a ``real[]`` (float32 values)."""
_VECTOR_NEAREST: Final[str] = (
    "SELECT mc.chunk_id, max(0.0, vec_distance_cosine(v.embedding, :query)) AS distance"
    + _VECTOR_JOIN
    + "JOIN {table} v ON v.chunk_key = c.id WHERE mc.manifest_id = :manifest {tags} "
    "ORDER BY distance, mc.chunk_id LIMIT :limit"
)
"""Exact cosine search over one manifest's chunks; tags filter before the ORDER BY. Rounding
can make the distance of a vector to itself a hair below zero: it is clamped to 0."""
_LIBSQL_VECTOR_NEAREST: Final[str] = _VECTOR_NEAREST.replace(
    "vec_distance_cosine", "vector_distance_cos"
)
"""``_VECTOR_NEAREST`` on a libSQL database (#474): libSQL's own cosine distance, which reads the
same little-endian float32 BLOBs, instead of sqlite-vec's (a libSQL server loads no extension)."""
_LIBSQL_VECTOR_PROBE: Final[str] = "SELECT vector_distance_cos(vector32('[1]'), vector32('[1]'))"
"""Answers on a libSQL database, fails on SQLite: whether the vector store can search there."""
LIBSQL_VECTORS: Final[str] = "libSQL vectors"
"""What the vector store needs to search on a libSQL database, as `/api/health` names it."""
_VECTOR_COVERAGE: Final[str] = (
    "SELECT count(*) AS chunks, count(v.chunk_key) AS embedded"
    + _VECTOR_JOIN
    + "LEFT JOIN {table} v ON v.chunk_key = c.id WHERE mc.manifest_id = :manifest"
)
"""Counts a manifest's chunk rows and those with a vector."""
_VECTOR_COVERAGE_MANY: Final[str] = (
    "SELECT mc.manifest_id AS manifest_id, count(*) AS chunks, count(v.chunk_key) AS embedded"
    + _VECTOR_JOIN
    + "LEFT JOIN {table} v ON v.chunk_key = c.id WHERE mc.manifest_id IN :manifests "
    "GROUP BY mc.manifest_id"
)
"""Counts the chunk rows of several manifests and those with a vector, one row per manifest."""
_VECTOR_MISSING: Final[str] = (
    "SELECT DISTINCT c.blob_sha, c.config_hash, c.position"
    + _VECTOR_JOIN
    + "LEFT JOIN {table} v ON v.chunk_key = c.id "
    "WHERE mc.manifest_id = :manifest AND v.chunk_key IS NULL "
    "ORDER BY c.blob_sha, c.config_hash, c.position LIMIT :limit"
)
"""A manifest's chunks without a vector, in a stable order."""
_VECTOR_MISSING_COUNT: Final[str] = (
    "SELECT count(DISTINCT c.id)" + _VECTOR_JOIN + "LEFT JOIN {table} v ON v.chunk_key = c.id "
    "WHERE mc.manifest_id = :manifest AND v.chunk_key IS NULL"
)
"""How many chunks ``_VECTOR_MISSING`` returns without a limit: a chunk held by several of the
manifest's paths (identical files) counts once, as it is embedded once (#431)."""
_HEADING_CHARACTERS: Final[str] = (
    "(SELECT coalesce(sum(length(h.value)), 0) FROM json_each(c.heading_path) h)"
)
"""The characters of a chunk's heading path (a JSON list)."""
_PENDING_CHUNKS: Final[str] = "FROM retrieval_chunks c WHERE c.id IN (SELECT c.id"
"""The stored chunks of some manifests, opened for ``_VECTOR_JOIN``."""
_VECTOR_PENDING: Final[str] = (
    "SELECT count(*) AS chunks, coalesce(sum(length(c.content) + "
    + _HEADING_CHARACTERS
    + "), 0) AS characters "
    + _PENDING_CHUNKS
    + _VECTOR_JOIN
    + "WHERE mc.manifest_id IN :manifests) {missing}"
)
"""Counts the distinct stored chunks of some manifests (and their characters), ``missing``
narrowing them to those without a vector in a space."""
_PENDING_FIRST: Final[str] = (
    "SELECT c.id, mc.manifest_id, mc.article_path, row_number() OVER (PARTITION BY c.id "
    "ORDER BY mc.manifest_id, mc.article_path) AS n"
)
"""Each stored chunk with every (manifest, path) holding it, its first one numbered 1."""
_PENDING_PER_ARTICLE: Final[str] = "SELECT manifest_id, article_path, count(*) AS chunks"
"""Counts per article (``FROM`` follows in ``_VECTOR_PENDING_ARTICLES``)."""
_VECTOR_PENDING_ARTICLES: Final[str] = (
    _PENDING_PER_ARTICLE
    + " FROM ("
    + _PENDING_FIRST
    + _VECTOR_JOIN
    + "WHERE mc.manifest_id IN :manifests {missing}) first_holders WHERE n = 1 "
    "GROUP BY manifest_id, article_path ORDER BY manifest_id, article_path"
)
"""The pending chunks per article, each chunk under its first manifest and path (for titles)."""
_VECTOR_ABSENT: Final[str] = "AND c.id NOT IN (SELECT chunk_key FROM {table})"
"""Narrows ``_VECTOR_PENDING`` to chunks without a vector in one space's table."""
PGVECTOR_EXTENSION: Final[str] = "vector"
"""pgvector's PostgreSQL extension. The store creates it (``CREATE EXTENSION IF NOT EXISTS``)
the first time it is needed, when it is not in the database yet; `/api/health` names it when it
cannot."""
PGVECTOR_MODULE: Final[str] = "pgvector.sqlalchemy"
"""The SQLAlchemy type of pgvector's Python package (``[ai]`` extra), imported only by a store
that is used (an embedding model is configured)."""
TRANSIENT_SQLSTATES: Final[tuple[str, ...]] = ("08", "25006", "40", "53", "55", "57")
"""SQLSTATE classes of a failure that may pass (connection, a read-only transaction, rollback,
resources, lock, operator intervention): checking for pgvector is tried again next time instead
of being given up."""
_PG_READ_ONLY: Final[str] = "SELECT current_setting('transaction_read_only')"
"""``on`` in a process that only reads (``serve --stdio``): it may not create the extension."""
_PG_EXTENSION_SCHEMA: Final[str] = (
    "SELECT n.nspname AS schema, has_schema_privilege(n.oid, 'USAGE') AS usable, "
    "current_user AS role "
    "FROM pg_extension e JOIN pg_namespace n ON n.oid = e.extnamespace WHERE e.extname = :name"
)
"""The schema pgvector is installed in (``public``, or e.g. ``extensions`` on Supabase): its type
and operator are named with it, whatever the role's ``search_path``; and whether this role may use
it (Supabase grants ``extensions`` to its own roles only)."""
EXTENSIONS_SCHEMA: Final[str] = "extensions"
"""Where Supabase keeps extensions: pgvector is created there when the schema exists and this
role may create in it, else in the role's first schema (``public``)."""
_PG_EXTENSIONS_SCHEMA_WRITABLE: Final[str] = (
    "SELECT CASE WHEN to_regnamespace(CAST(:schema AS text)) IS NULL THEN false "
    "ELSE has_schema_privilege(CAST(:schema AS text), 'CREATE') END"
)
"""Whether ``EXTENSIONS_SCHEMA`` exists and this role may create objects in it."""
_PG_EXTENSION_CREATE: Final[str] = "CREATE EXTENSION IF NOT EXISTS {extension}{schema}"
"""Installs pgvector in the database (needs a superuser: it is not a trusted extension;
Supabase lets its ``postgres`` role). ``{schema}`` is empty or `` WITH SCHEMA <schema>``."""
_PG_VECTOR_CREATE: Final[str] = (
    "CREATE TABLE {table} ("
    "chunk_key INTEGER PRIMARY KEY REFERENCES retrieval_chunks (id) ON DELETE CASCADE, "
    "embedding {schema}.vector({dimensions}) NOT NULL)"
)
"""A space's vector table: a fixed ``vector(<dimensions>)`` per ``retrieval_chunks`` row. No
index: search is exact (an HNSW index would stop at 2,000 dimensions; the column goes to 16,000)."""
_PG_VECTOR_INLINE: Final[str] = "ALTER TABLE {table} ALTER COLUMN embedding SET STORAGE MAIN"
"""Keeps each vector in its row instead of TOAST (pgvector's default, ``EXTERNAL``) whenever it
fits in a page: a search reads every vector of a manifest, and fetching each from TOAST made
#242's benchmark (50,000 vectors of 1,024 dimensions) about 2.5 times slower. A vector too large
for a page (over about 2,000 dimensions) still goes to TOAST."""
_PG_VECTOR_ANALYZE: Final[str] = "ANALYZE {table}"
"""Gives the planner a space's statistics when it is activated: right after it was filled, before
autovacuum got to it, the manifest join was planned as a nested loop (about 5 times slower)."""
_PG_VECTOR_UPSERT: Final[str] = (
    "INSERT INTO {table} (chunk_key, embedding) "
    "VALUES (:key, CAST(:embedding AS {schema}.vector)) "
    "ON CONFLICT (chunk_key) DO UPDATE SET embedding = excluded.embedding"
)
"""Stores or replaces one vector."""
_PG_VECTOR_NEAREST: Final[str] = (
    "SELECT mc.chunk_id, "
    "GREATEST(0.0, v.embedding OPERATOR({schema}.<=>) CAST(:query AS {schema}.vector)) AS distance"
    + _VECTOR_JOIN
    + "JOIN {table} v ON v.chunk_key = c.id WHERE mc.manifest_id = :manifest {tags} "
    "ORDER BY distance, mc.chunk_id LIMIT :limit"
)
"""Exact cosine search (pgvector's ``<=>``) over one manifest's chunks, as ``_VECTOR_NEAREST``
does on SQLite: tags filter before the ORDER BY, and a distance below zero is clamped to 0."""
_PG_HEADING_CHARACTERS: Final[str] = (
    "(SELECT coalesce(sum(length(h)), 0) FROM json_array_elements_text(c.heading_path::json) h)"
)
"""``_HEADING_CHARACTERS`` with PostgreSQL's JSON functions."""
_PG_VECTOR_PENDING: Final[str] = _VECTOR_PENDING.replace(
    _HEADING_CHARACTERS, _PG_HEADING_CHARACTERS
)
"""``_VECTOR_PENDING`` on PostgreSQL (the rest of the SQL is the same)."""
