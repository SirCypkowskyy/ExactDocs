"""The vector store on PostgreSQL: pgvector, one ``vector(<dimensions>)`` table per space.

It keeps the layout of the SQLite store (``sqlite_vectors``): ``retrieval_embedding_spaces``
lists the spaces, and the vectors of a space live in ``retrieval_vec_<id>``, which this adapter
creates and drops, each row a ``retrieval_chunks`` row (``ON DELETE CASCADE``) and its vector.
Search is exact, pgvector's cosine distance ``<=>`` over one manifest's chunks, with no index:
the same results and order as on SQLite, and no limit at 2,000 dimensions as an HNSW index would
have.

pgvector's extension is looked for (and created when the role may) once per process, the first
time the store is needed: an instance without an embedding model never asks. Its Python package
(``[ai]`` extra) is imported only then, for its SQLAlchemy type.
"""

from exactdocs.retrieval.adapters.driven.postgres_vectors._index import PostgresVectorIndex

__all__ = [
    "PostgresVectorIndex",
]
