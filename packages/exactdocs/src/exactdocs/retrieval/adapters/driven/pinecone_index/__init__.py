"""Pinecone as the vector index (``pinecone``, #362): ``EXACTDOCS_VECTOR_BACKEND=pinecone``.

The vectors of every version live in one namespace of a Pinecone index (``namespace``, one per
ExactDocs instance, so instances can share an index), each with its manifest, library, space
and tags as metadata. A vector's ID is ``<manifest>#<space>#<chunk>`` (each part
percent-quoted), so a version is deleted by listing its ID prefix: serverless indexes cannot
delete by metadata filter. Every search filters on the space and the versions asked for, so
nothing of another version is ever returned.

Vectors are stored at unit length, so a ``cosine`` or a ``dotproduct`` index ranks them by
cosine. A space whose model has fewer dimensions than the index is padded with zeros (cosine is
unchanged), so an index serves an embedding model as long as its dimension is at least the
model's. With ``hybrid = true`` (a ``dotproduct`` index), each vector also carries a sparse
vector of its chunk's terms and ``hybrid`` asks Pinecone for one sparse-dense query
(``NativeHybrid``) instead of ExactDocs fusing BM25 and the vectors.

The client is the official SDK's asyncio, HTTP-only client: no gRPC, no protobuf.
"""

from exactdocs.retrieval.adapters.driven.pinecone_index._factories import (
    pinecone_options,
    vector_backend,
)
from exactdocs.retrieval.adapters.driven.pinecone_index._hybrid import PineconeHybridVectorBackend
from exactdocs.retrieval.adapters.driven.pinecone_index._options import PineconeOptions
from exactdocs.retrieval.adapters.driven.pinecone_index._rows import entry_terms
from exactdocs.retrieval.adapters.driven.pinecone_index._vectors import PineconeVectorBackend

__all__ = [
    "PineconeHybridVectorBackend",
    "PineconeOptions",
    "PineconeVectorBackend",
    "entry_terms",
    "pinecone_options",
    "vector_backend",
]
