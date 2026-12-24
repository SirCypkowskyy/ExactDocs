"""The SQL statements the index runs, prepared once."""

from typing import Any

from sqlalchemy import bindparam, text

from exactdocs.retrieval.constants._indexes._sqlite import (
    _COUNT,
    _FTS_INSERT,
    _SEARCH,
    FTS_COLUMNS,
    FTS_NAMES,
    FTS_WEIGHTS,
    PHRASE_CONDITION,
    PHRASED,
    TAG_CONDITIONS,
)

chunks_after = text(
    "SELECT id, heading_path, content FROM retrieval_chunks WHERE id > :after "
    "ORDER BY id LIMIT :limit"
)
not_in_next = text(
    """
    SELECT c.id, c.heading_path, c.content FROM retrieval_chunks c
    WHERE NOT EXISTS (SELECT 1 FROM retrieval_search_next s WHERE s.rowid = c.id)
    """
)
_values = ", ".join(f":{name}" for name, _ in FTS_COLUMNS)
insert_next = text(
    _FTS_INSERT.format(table="retrieval_search_next", columns=FTS_NAMES, values=_values)
)

missing_chunks = text(
    """
    SELECT c.id, c.position FROM retrieval_chunks c
    WHERE c.blob_sha = :blob AND c.config_hash = :config
      AND NOT EXISTS (SELECT 1 FROM retrieval_search s WHERE s.rowid = c.id)
    """
)
insert_rows = text(_FTS_INSERT.format(table="retrieval_search", columns=FTS_NAMES, values=_values))


def _statements(template: str, *, phrased: bool = False) -> dict[object, Any]:
    """Prepare one statement per tag-match condition from an SQL template.

    Args:
        template: The SQL, with ``{tags}`` where the tag condition goes and ``{phrased}`` and
            ``{phrases}`` where the phrases' CTE and condition go.
        phrased: Whether the query quotes a phrase (`PHRASED`, `PHRASE_CONDITION`).

    Returns:
        The statements by tag match (``None``: no tag filter), ``manifests`` expanding.
    """
    return {
        match: text(
            template.format(
                tags=sql,
                weights=FTS_WEIGHTS,
                phrased=PHRASED if phrased else "",
                phrases=PHRASE_CONDITION if phrased else "",
            )
        ).bindparams(bindparam("manifests", expanding=True))
        for match, sql in TAG_CONDITIONS.items()
    }


search_statements, count_statements = _statements(_SEARCH), _statements(_COUNT)
phrase_statements = _statements(_SEARCH, phrased=True)
