"""Chroma as the vector backend (#361): ``EXACTDOCS_VECTOR_BACKEND=chroma``.

Each embedding space is one collection, ``<collection>_space<id>``, created on the space's first
write with cosine distance and the space's dimensions in its metadata. A record is one chunk of one
version (its ID is derived from the manifest and chunk IDs), with ``manifest_id``, ``library``,
``version_id``, ``chunk_id``, ``article_path`` and ``headings`` as metadata, and one ``tag:<tag>``
key per tag, so every search filters on the asked versions' ``manifest_id`` (and tags) in Chroma,
before ranking. The metadata is scalars only: list metadata is not reliable in Chroma 1.5.9 (a
record reads back, and over HTTP is filtered by, list values of other records).

ExactDocs passes its own vectors in: no collection carries an embedding function, and no record
or query carries text to embed, so Chroma never runs a model (none is downloaded either). Chroma
does not fuse keyword and vector search here: ExactDocs fuses its own BM25 index with the
nearest vectors, as with the database.

Two connection modes, from the options: ``url`` (a Chroma server or Chroma Cloud, through the
HTTP client; the ``chroma`` extra, ``chromadb-client``) or ``path`` (the embedded persistent
client, in a local directory; the ``chroma-local`` extra, the full ``chromadb``). The client is
synchronous: each call runs in a worker thread, within the ``timeout`` option.

Everything here is derived data: ``exactdocs index rebuild`` writes it again from the database.
Only this package imports ``chromadb``.
"""

from exactdocs.retrieval.adapters.driven.chroma_index._client import close_client
from exactdocs.retrieval.adapters.driven.chroma_index._factories import vector_backend
from exactdocs.retrieval.adapters.driven.chroma_index._queries import search_filter
from exactdocs.retrieval.adapters.driven.chroma_index._rows import record_metadata
from exactdocs.retrieval.adapters.driven.chroma_index._vectors import ChromaVectorBackend

__all__ = [
    "ChromaVectorBackend",
    "close_client",
    "record_metadata",
    "search_filter",
    "vector_backend",
]
