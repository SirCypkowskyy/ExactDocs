"""The SQL statements the index runs, prepared once."""

from typing import Any

from sqlalchemy import bindparam, text

from exactdocs.retrieval.constants._indexes._postgres import (
    _PG_COUNT,
    _PG_PHRASES,
    _PG_QUERY,
    _PG_SEARCH,
    POSTGRES_TAG_CONDITIONS,
)

missing_chunks = text(
    """
    SELECT c.id, c.position FROM retrieval_chunks c
    WHERE c.blob_sha = :blob AND c.config_hash = :config
      AND NOT EXISTS (SELECT 1 FROM retrieval_search s WHERE s.chunk_id = c.id)
    """
)
insert_rows = text(
    "INSERT INTO retrieval_search (chunk_id, heading, path, body, identifiers) "
    "VALUES (:chunk_id, :heading, :path, :body, :identifiers)"
)
chunks_after = text(
    "SELECT id, heading_path, content FROM retrieval_chunks WHERE id > :after "
    "ORDER BY id LIMIT :limit"
)
not_in_next = text(
    """
    SELECT c.id, c.heading_path, c.content FROM retrieval_chunks c
    WHERE NOT EXISTS (SELECT 1 FROM retrieval_search_next s WHERE s.chunk_id = c.id)
    """
)
insert_next = text(
    "INSERT INTO retrieval_search_next (chunk_id, heading, path, body, identifiers) "
    "VALUES (:chunk_id, :heading, :path, :body, :identifiers)"
)


def _statements(template: str) -> dict[tuple[object, bool], Any]:
    """Return the statement of each tag condition, with and without quoted phrases.

    Args:
        template: The SQL, with ``{query}``, ``{tags}`` and ``{phrases}`` slots.

    Returns:
        One statement per ``POSTGRES_TAG_CONDITIONS`` key and whether the query quotes a phrase,
        with the manifests bound as a list.
    """
    return {
        (match, phrased): text(
            template.format(query=_PG_QUERY, tags=sql, phrases=_PG_PHRASES if phrased else "")
        ).bindparams(bindparam("manifests", expanding=True))
        for match, sql in POSTGRES_TAG_CONDITIONS.items()
        for phrased in (False, True)
    }


search_statements, count_statements = _statements(_PG_SEARCH), _statements(_PG_COUNT)
