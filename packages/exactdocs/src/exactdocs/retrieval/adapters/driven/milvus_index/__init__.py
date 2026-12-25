"""Milvus as the vector backend (#360): ``EXACTDOCS_VECTOR_BACKEND=milvus``.

Each embedding space is one collection, ``<collection>_space<id>``, created on the space's first
write with the space's dimensions and cosine similarity. A row is one chunk of one version (its
primary key is derived from the manifest and chunk IDs, so writing it again replaces it) with
``manifest_id``, ``library``, ``version_id``, ``chunk_id``, ``article_path`` and ``tags``
fields; ``manifest_id``, ``library`` and ``version_id`` carry a scalar (inverted) index, and so do
the tags on a server. Every search filters on the asked versions' ``manifest_id`` (and the tags)
in Milvus, before ranking, so another version's chunks are never returned.

Native hybrid (``NativeHybrid``, on unless ``hybrid = false``): a row also keeps its words
(``identifier_tokens`` of its headings and text) in an analyzed ``text`` field, which a BM25
function turns into a sparse vector; ``hybrid`` asks Milvus for both halves, sparse BM25 and
dense cosine, fused by Milvus' RRF ranker, in one request.

Two connection modes, from the ``uri`` option: a Milvus server or Zilliz Cloud
(``http(s)://...``, with ``token``: ``user:password`` or an API key, from the environment or
``token_file``), or Milvus Lite, the embedded engine, on a local ``.db`` directory (the
``milvus-lite`` extra). The client is synchronous: each call runs in a worker thread.

Everything here is derived data: ``exactdocs index rebuild`` writes it again from the database.
Only this package imports ``pymilvus`` (the ``milvus`` extra) and ``milvus_lite``.
"""

from exactdocs.retrieval.adapters.driven.milvus_index._factories import vector_backend
from exactdocs.retrieval.adapters.driven.milvus_index._hybrid import MilvusHybridVectorBackend
from exactdocs.retrieval.adapters.driven.milvus_index._rows import bm25_text
from exactdocs.retrieval.adapters.driven.milvus_index._vectors import MilvusVectorBackend

__all__ = [
    "MilvusHybridVectorBackend",
    "MilvusVectorBackend",
    "bm25_text",
    "vector_backend",
]
