"""The document of an entry: its key, the filter fields and the words."""

import base64
from typing import Any

from exactdocs.retrieval.constants._search_servers import (
    AZURE_SEARCH_KEY_FIELD,
    AZURE_SEARCH_SEMANTIC_FIELDS,
    AZURE_SEARCH_TEXT_FIELDS,
)
from exactdocs.retrieval.models import IndexEntry, identifier_tokens

type Document = dict[str, Any]


def document_key(manifest_id: str, chunk_id: str) -> str:
    """Return the document key of a chunk of a version.

    Args:
        manifest_id: The version's manifest.
        chunk_id: The chunk.

    Returns:
        URL-safe base64 of both (keys may hold letters, digits, ``_``, ``-`` and ``=`` only).
    """
    return base64.urlsafe_b64encode(f"{manifest_id}\n{chunk_id}".encode()).decode("ascii")


def _text_fields(entry: IndexEntry) -> Document:
    """Return an entry's three word fields: its heading, the headings above, its text.

    Args:
        entry: The entry.

    Returns:
        The fields, each the text's ``identifier_tokens``.
    """
    heading = entry.heading_path[-1] if entry.heading_path else ""
    return dict(
        zip(
            AZURE_SEARCH_TEXT_FIELDS,
            (
                identifier_tokens(heading),
                identifier_tokens(" / ".join(entry.heading_path[:-1])),
                identifier_tokens(entry.content),
            ),
            strict=True,
        )
    )


def entry_document(
    entry: IndexEntry, write_id: str, *, words: bool, semantic: bool = False
) -> Document:
    """Return the document of an entry, without its vector.

    Args:
        entry: The entry.
        write_id: The mark of the write that puts it.
        words: Whether it carries the words (the search index, a hybrid space).
        semantic: Whether it carries its headings and text as plain text, for the semantic
            ranker (a space with a semantic configuration).

    Returns:
        The document.
    """
    document: Document = {
        AZURE_SEARCH_KEY_FIELD: document_key(entry.manifest_id, entry.chunk_id),
        "manifest_id": entry.manifest_id,
        "library": entry.library,
        "version_id": entry.version_id,
        "chunk_id": entry.chunk_id,
        "article_path": entry.article_path,
        "tags": list(entry.tags),
        "write_id": write_id,
    }
    if semantic:
        title, content = AZURE_SEARCH_SEMANTIC_FIELDS
        document |= {title: " / ".join(entry.heading_path), content: entry.content}
    return document | _text_fields(entry) if words else document
