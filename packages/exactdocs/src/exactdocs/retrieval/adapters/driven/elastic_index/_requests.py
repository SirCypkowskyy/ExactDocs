"""The bodies ExactDocs sends both engines, and what it reads from their answers."""

import hashlib
import unicodedata
from collections.abc import Mapping, Sequence

from exactdocs.retrieval.adapters.driven.elastic_index._answer import Json
from exactdocs.retrieval.adapters.driven.elastic_index._options import ElasticOptions
from exactdocs.retrieval.constants._search_servers import (
    ELASTIC_ERROR_CHARS,
    ELASTIC_FIELD_BOOSTS,
    ELASTIC_TIE_BREAKER,
    ELASTIC_WORDS_PATTERN,
)
from exactdocs.retrieval.kinds import ElasticFlavour
from exactdocs.retrieval.models import (
    IndexEntry,
    TagFilter,
    TagMatch,
    TextQuery,
    identifier_tokens,
)


def error_reason(status: int, body: object) -> str:
    """Say in a few words why the cluster refused a request (its error type and reason).

    Args:
        status: The HTTP status.
        body: The error answer (JSON or text).

    Returns:
        ``<status> <type>: <reason>``, cut to ``ELASTIC_ERROR_CHARS``.
    """
    error = body.get("error") if isinstance(body, Mapping) else body
    if isinstance(error, Mapping):
        causes = error.get("root_cause") or [error]
        first = causes[0] if isinstance(causes, list) and causes else error
        text = f"{first.get('type', 'error')}: {first.get('reason', '')}"
    else:
        text = str(error or "no reason given")
    return f"{status} {text}"[:ELASTIC_ERROR_CHARS]


def doc_id(manifest_id: str, chunk_id: str) -> str:
    """Return the document ID of a chunk of a version (index IDs are limited to 512 bytes).

    Args:
        manifest_id: The version.
        chunk_id: The chunk.

    Returns:
        A hex digest of both.
    """
    return hashlib.sha256(f"{manifest_id}\x00{chunk_id}".encode()).hexdigest()


def document(entry: IndexEntry) -> Json:
    """Return the document of an entry: its keys, its text fields and its vector, if any.

    Args:
        entry: The entry.

    Returns:
        The document.
    """
    heading_path = [unicodedata.normalize("NFC", h) for h in entry.heading_path]
    content = unicodedata.normalize("NFC", entry.content)
    document: Json = {
        "manifest_id": entry.manifest_id,
        "library": entry.library,
        "version_id": entry.version_id,
        "chunk_id": entry.chunk_id,
        "article_path": entry.article_path,
        "tags": list(entry.tags),
        "heading": heading_path[-1] if heading_path else "",
        "path": " / ".join(heading_path[:-1]),
        "body": content,
        "identifiers": identifier_tokens(f"{' / '.join(heading_path)}\n{content}"),
    }
    if entry.vector is not None:
        document["vector"] = list(entry.vector)
    return document


def filters(manifest_ids: Sequence[str], tag_filter: TagFilter) -> list[Json]:
    """Return the filters of a search: the versions, then the tags.

    Args:
        manifest_ids: The versions searched.
        tag_filter: Which tags a chunk's article must carry.

    Returns:
        ``bool`` filter clauses.
    """
    clauses: list[Json] = [{"terms": {"manifest_id": list(dict.fromkeys(manifest_ids))}}]
    if tag_filter.tags and tag_filter.match is TagMatch.ALL:
        clauses.extend({"term": {"tags": tag}} for tag in tag_filter.tags)
    elif tag_filter.tags:
        clauses.append({"terms": {"tags": list(tag_filter.tags)}})
    return clauses


def text_query(manifest_ids: Sequence[str], query: TextQuery, tag_filter: TagFilter) -> Json:
    """Return the BM25 query: any term in any text field, weighted, within the versions.

    Each term scores in its best field (``dis_max``, ``ELASTIC_TIE_BREAKER``), and the terms'
    scores add up: a term in both a section's heading and its text is not counted twice.

    Args:
        manifest_ids: The versions searched.
        query: The query's terms (alternatives); its text is never parsed.
        tag_filter: Which tags a chunk's article must carry.

    Returns:
        A ``bool`` query.
    """
    return {
        "bool": {
            "filter": filters(manifest_ids, tag_filter),
            "should": [
                {
                    "dis_max": {
                        "queries": [
                            {"match": {name: {"query": term, "boost": boost}}}
                            for name, boost in ELASTIC_FIELD_BOOSTS.items()
                        ],
                        "tie_breaker": ELASTIC_TIE_BREAKER,
                    }
                }
                for term in query.terms
            ],
            "minimum_should_match": 1,
        }
    }


def settings(options: ElasticOptions, flavour: ElasticFlavour) -> Json:
    """Return an index's settings: its shards and the analyzers of the text fields.

    Args:
        options: The backend's options.
        flavour: The engine.

    Returns:
        The ``settings`` of an index creation.
    """
    index: Json = {"number_of_shards": options.number_of_shards}
    if options.number_of_replicas is not None:
        index["number_of_replicas"] = options.number_of_replicas
    if flavour == ElasticFlavour.OPENSEARCH:
        index["knn"] = True
    return {
        "index": index,
        "analysis": {
            "tokenizer": {
                "exactdocs_words": {
                    "type": "pattern",
                    "pattern": ELASTIC_WORDS_PATTERN,
                    "group": 0,
                }
            },
            "analyzer": {
                "exactdocs_words": {
                    "type": "custom",
                    "tokenizer": "exactdocs_words",
                    "filter": ["lowercase", "asciifolding"],
                },
                "exactdocs_identifiers": {"type": "custom", "tokenizer": "whitespace"},
            },
        },
    }


def mappings(flavour: ElasticFlavour, dimensions: int | None) -> Json:
    """Return an index's mappings: keyword keys, analysed text and, for vectors, the vector.

    Args:
        flavour: The engine.
        dimensions: The space's dimensions; ``None`` for the search index.

    Returns:
        The ``mappings`` of an index creation.
    """
    words = {"type": "text", "analyzer": "exactdocs_words"}
    properties: Json = {
        "manifest_id": {"type": "keyword"},
        "library": {"type": "keyword"},
        "version_id": {"type": "keyword"},
        "chunk_id": {"type": "keyword"},
        "article_path": {"type": "keyword", "index": False},
        "tags": {"type": "keyword"},
        "heading": words,
        "path": words,
        "body": words,
        "identifiers": {"type": "text", "analyzer": "exactdocs_identifiers"},
    }
    if dimensions is not None and flavour == ElasticFlavour.OPENSEARCH:
        properties["vector"] = {
            "type": "knn_vector",
            "dimension": dimensions,
            "method": {"name": "hnsw", "engine": "lucene", "space_type": "cosinesimil"},
        }
    elif dimensions is not None:
        properties["vector"] = {
            "type": "dense_vector",
            "dims": dimensions,
            "index": True,
            "similarity": "cosine",
            "index_options": {"type": "hnsw"},  # unquantised: distances as the database's
        }
    return {"dynamic": "strict", "properties": properties}


def distance(score: float) -> float:
    """Turn a cosine kNN score, ``(1 + cos) / 2`` in both engines, into a cosine distance.

    Args:
        score: The score.

    Returns:
        ``1 - cos``, within 0 to 2.
    """
    return min(2.0, max(0.0, 2.0 - 2.0 * score))


def already_exists(body: Json) -> bool:
    """Tell whether an index creation failed only because another writer created it first.

    Args:
        body: The error answer.

    Returns:
        True for ``resource_already_exists_exception``.
    """
    error = body.get("error")
    return isinstance(error, Mapping) and error.get("type") == "resource_already_exists_exception"
