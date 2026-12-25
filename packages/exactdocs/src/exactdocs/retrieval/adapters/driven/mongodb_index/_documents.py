"""What MongoDB stores for a chunk: its document, and the search indexes over it."""

from collections.abc import Sequence
from typing import Any

from bson.binary import Binary, BinaryVectorDtype

from exactdocs.retrieval.constants._search_servers import (
    MONGODB_ANALYZER,
    MONGODB_FILTER_FIELDS,
    MONGODB_TEXT_FIELDS,
)
from exactdocs.retrieval.models import IndexEntry, as_float32, identifier_tokens

type Document = dict[str, Any]


def text_fields(entry: IndexEntry) -> Document:
    """Return an entry's three text fields: its heading, the headings above, its text.

    Args:
        entry: The entry.

    Returns:
        The fields, each the text's ``identifier_tokens``.
    """
    heading = entry.heading_path[-1] if entry.heading_path else ""
    return {
        "heading": identifier_tokens(heading),
        "path": identifier_tokens(" / ".join(entry.heading_path[:-1])),
        "body": identifier_tokens(entry.content),
    }


def entry_document(entry: IndexEntry, write_id: str) -> Document:
    """Return the document of an entry, without its words or vector.

    Args:
        entry: The entry.
        write_id: The mark of the write that puts it.

    Returns:
        The document.
    """
    return {
        "_id": {"manifest_id": entry.manifest_id, "chunk_id": entry.chunk_id},
        "manifest_id": entry.manifest_id,
        "library": entry.library,
        "version_id": entry.version_id,
        "chunk_id": entry.chunk_id,
        "article_path": entry.article_path,
        "tags": list(entry.tags),
        "write_id": write_id,
    }


def float32_vector(values: Sequence[float]) -> Binary:
    """Pack a vector as BSON float32 (a quarter of an array of doubles' size).

    Args:
        values: The values.

    Returns:
        The BSON vector.
    """
    return Binary.from_vector(list(as_float32(values)), BinaryVectorDtype.FLOAT32)


def search_definition() -> Document:
    """Return the Atlas Search index definition: the words, and the filter fields as tokens.

    Returns:
        The definition.
    """
    words = {
        "type": "string",
        "analyzer": MONGODB_ANALYZER,
        "searchAnalyzer": MONGODB_ANALYZER,
        "indexOptions": "freqs",
        "store": False,
    }
    fields: Document = {name: dict(words) for name in MONGODB_TEXT_FIELDS}
    fields |= {name: {"type": "token"} for name in MONGODB_FILTER_FIELDS}
    return {"mappings": {"dynamic": False, "fields": fields}}


def vector_definition(dimensions: int) -> Document:
    """Return the Atlas Vector Search index definition of a space.

    Args:
        dimensions: The space's dimensions.

    Returns:
        The definition: the vector (cosine) and the filter fields.
    """
    vector = {"type": "vector", "path": "vector", "numDimensions": dimensions}
    return {
        "fields": [
            vector | {"similarity": "cosine"},
            *({"type": "filter", "path": name} for name in MONGODB_FILTER_FIELDS),
        ]
    }


def index_dimensions(index: Document) -> int | None:
    """Read the dimensions of an existing vector index.

    Args:
        index: The index, as ``list_search_indexes`` gives it.

    Returns:
        Its vector field's dimensions, or ``None`` when it has none.
    """
    definition = index.get("latestDefinition") or index.get("definition") or {}
    for spec in definition.get("fields", []):
        if spec.get("type") == "vector":
            return int(spec.get("numDimensions", 0))
    return None


def accept_index(name: str, index: Document) -> None:
    """Accept any existing full-text index.

    Args:
        name: The index.
        index: Its description.
    """
    del name, index
