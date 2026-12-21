"""Elasticsearch and OpenSearch as the search and vector backends (#354): what both share.

The two engines answer the same REST API for everything ExactDocs asks (index mappings, bulk
writes, delete by query, BM25 ``bool``/``match`` queries, composite aggregations), so this module
builds the requests and reads the answers once; ``elasticsearch_index`` and ``opensearch_index``
only add their client (``Engine``: one request in, the JSON answer out) and their options. Where
the engines differ (the vector field, the kNN query, the native hybrid query) the ``flavour``
decides. Nothing here imports either client.

**Indexes.** The search index is ``<prefix>-search``; each embedding space has its own
``<prefix>-vectors-<space ID>`` (its dimensions are fixed in the mapping, and dropping a space
deletes one index). Every document is one chunk of one version (``IndexEntry``), keyed by its
manifest and chunk ID, with ``manifest_id``, ``library``, ``version_id``, ``chunk_id``,
``article_path`` and ``tags`` as ``keyword`` fields: every search filters by manifest ID inside
the cluster, so another version's chunk never comes back. Vector documents carry the same text
fields as search documents, for the native hybrid query.

**Identifiers.** The heading, path and text fields use the ``exactdocs_words`` analyzer: words
of letters, digits, marks and ``-_.`` (``retry_policy``, ``v1.4.0``, ``--dry-run`` stay whole),
lower case and ASCII-folded, nothing trimmed (as FTS5's tokenizer). The ``identifiers``
field holds ``identifier_tokens`` of the heading path and text (``retryPolicy`` is
``retrypolicy retry policy``), whitespace-separated, so camelCase, snake_case and dotted names
are found by their whole and by their parts, as in the database's own indexes. The query is
never parsed: each of its terms (``TextQuery.terms``) is a ``dis_max`` of one ``match`` per
field, with the database engines' weights (``ELASTIC_FIELD_BOOSTS``), so a term counts in its
best field as FTS5 saturates it once over all columns; the terms are OR-ed and their scores add
up (#472).

**Native hybrid.** Elasticsearch fuses the BM25 and kNN halves with its RRF retriever;
OpenSearch with a ``hybrid`` query and a normalisation search pipeline (``<prefix>-hybrid``,
created at start). A cluster that refuses it (Elasticsearch's RRF needs an Enterprise or trial
licence; OpenSearch needs the neural-search plugin) gets the same two halves asked separately and
fused here with reciprocal rank fusion, as ExactDocs fuses the database's; the start logs it once.
"""

from exactdocs.retrieval.adapters.driven.elastic_index._answer import Answer
from exactdocs.retrieval.adapters.driven.elastic_index._engine import Engine
from exactdocs.retrieval.adapters.driven.elastic_index._factories import (
    make_search_backend,
    make_vector_backend,
)
from exactdocs.retrieval.adapters.driven.elastic_index._options import ElasticOptions
from exactdocs.retrieval.adapters.driven.elastic_index._parsing import parse_options
from exactdocs.retrieval.adapters.driven.elastic_index._requests import error_reason
from exactdocs.retrieval.adapters.driven.elastic_index._search import ElasticSearchBackend
from exactdocs.retrieval.adapters.driven.elastic_index._vectors import ElasticVectorBackend

__all__ = [
    "Answer",
    "ElasticOptions",
    "ElasticSearchBackend",
    "ElasticVectorBackend",
    "Engine",
    "error_reason",
    "make_search_backend",
    "make_vector_backend",
    "parse_options",
]
