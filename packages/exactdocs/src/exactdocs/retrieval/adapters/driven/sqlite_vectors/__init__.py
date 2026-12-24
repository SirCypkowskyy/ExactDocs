"""sqlite-vec as the vector store of a SQLite database, or libSQL's own vectors (#474).

The tables (`vector_tables.py`) are plain SQLite: each vector is a little-endian float32 BLOB,
the format sqlite-vec reads, so storing, backing up and restoring them needs no extension; only
the distance function in `nearest` does.
"""

from exactdocs.retrieval.adapters.driven.sqlite_vectors._index import SqliteVectorIndex
from exactdocs.retrieval.adapters.driven.sqlite_vectors._rows import unpack

__all__ = [
    "SqliteVectorIndex",
    "unpack",
]
