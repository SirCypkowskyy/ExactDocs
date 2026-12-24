"""The SQL statements the searches and counts run, prepared once."""

from typing import Any

from sqlalchemy import bindparam, text

from exactdocs.retrieval.constants._indexes._postgres import (
    _PG_COUNT_BM25,
    _PG_PHRASES,
    _PG_QUERY,
    _PG_SEARCH_BM25,
    _PG_SEARCH_MATCH,
    _PG_SEARCH_MATCH_WHOLE,
    POSTGRES_TAG_CONDITIONS,
)


def _statements(template: str) -> dict[tuple[object, bool, bool], Any]:
    """Return the statement of each tag condition, with and without whole identifiers or phrases.

    Args:
        template: The SQL, with ``{match}``, ``{query}``, ``{tags}`` and ``{phrases}`` slots.

    Returns:
        One statement per ``POSTGRES_TAG_CONDITIONS`` key, whether the query has a whole
        identifier and whether it quotes a phrase, with the manifests bound as a list.
    """
    return {
        (match, whole, phrased): text(
            template.format(
                match=_PG_SEARCH_MATCH_WHOLE if whole else _PG_SEARCH_MATCH,
                query=_PG_QUERY,
                tags=sql,
                phrases=_PG_PHRASES if phrased else "",
            )
        ).bindparams(bindparam("manifests", expanding=True))
        for match, sql in POSTGRES_TAG_CONDITIONS.items()
        for whole in (False, True)
        for phrased in (False, True)
    }


search_statements, count_statements = _statements(_PG_SEARCH_BM25), _statements(_PG_COUNT_BM25)
