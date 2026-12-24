"""Azure AI Search as the search and vector backend (#353).

``EXACTDOCS_SEARCH_BACKEND=azure_search`` / ``EXACTDOCS_VECTOR_BACKEND=azure_search``. Every entry
is one document, keyed by its manifest and chunk IDs: in the ``index`` option's index for the
full-text search, and in ``<index>-space<id>`` for an embedding space. Each document carries
``manifest_id``, ``library``, ``version_id``, ``chunk_id`` and ``tags`` as filterable fields, and
the chunk's words as ``identifier_tokens`` (whole identifiers and their parts) in three fields
analysed by whitespace only and weighted by a scoring profile as the database's indexes weigh
them (the section's heading, its ancestors, its text). A space's documents carry the vector too
(``Collection(Edm.Single)``, HNSW, cosine, the embedding model's dimensions).

An index is created when it is missing (the search index when the backend opens, a space's on
its first write); one that exists with another schema (another field type, analyzer or vector
dimensions) is never written to: the error names the index and what differs. Every query
filters on the asked versions' ``manifest_id`` (and the tags) with an OData filter, inside Azure
and before ranking (vectors are pre-filtered), so another version's chunks are never returned.
Azure AI Search indexes in near real time, so every write marks its documents (``write_id``) and
returns once the index counts them all (a delete: once it counts none of them).

With the ``hybrid`` option (on by default) a space's documents carry the words too, and
``hybrid`` is one Azure hybrid query (BM25 and the vector query, fused by Azure with reciprocal
rank fusion). With the ``semantic_configuration`` option too (#473), the backend is a
``NativeRerank`` one: a space's documents also carry their headings and text as plain text
(``title``, ``content``), its index has a semantic configuration of that name over them (added to
an existing index when missing; one of that name over other fields is refused), and a search that
asks for reranking is one hybrid query reranked by Azure's semantic ranker (``semanticQuery``, the
query's text; the BM25 half keeps its escaped full Lucene query). When the ranker cannot rerank
(over capacity), Azure answers in the hybrid order and the hits say they were not reranked.

Requests go through azure-core's ``AsyncioRequestsTransport`` (no aiohttp); the tests inject an
in-process fake of the REST API as the transport. Credentials are an admin API key (from the
environment or a file, never logged: azure-core redacts the ``api-key`` header, and no message
here repeats it) or Entra ID (``DefaultAzureCredential`` or a managed identity, through the sync
``azure-identity`` credentials run in a thread).

Everything here is derived data: ``exactdocs index rebuild`` writes it again from the database.
Its client, ``azure-search-documents``, is the ``azure-search`` extra; only this package imports
it.
"""

from exactdocs.retrieval.adapters.driven.azure_search_index._factories import (
    search_backend,
    vector_backend,
)
from exactdocs.retrieval.adapters.driven.azure_search_index._search import AzureSearchBackend
from exactdocs.retrieval.adapters.driven.azure_search_index._vectors import (
    AzureHybridVectorBackend,
    AzureSemanticVectorBackend,
    AzureVectorBackend,
)

__all__ = [
    "AzureHybridVectorBackend",
    "AzureSearchBackend",
    "AzureSemanticVectorBackend",
    "AzureVectorBackend",
    "search_backend",
    "vector_backend",
]
