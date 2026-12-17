"""The search index ranks by the heading, path and text split into identifier parts (#732).

Revision ID: 9c3e5a7f1d24
Revises: 5b7e2d9c41a6

Three columns are added beside the heading, path and text: the same split by `identifier_tokens`
(`retryPolicy` as `retrypolicy retry policy`, `.strict()` as `strict`). The split ones rank; the
ones as written stay for snippets and quoted phrases. On the golden set's held-out part this and
prefix matches put the answer first for 78.2% of questions against 69.9%
(docs/decisions/lexical-search.md). FTS5 tables cannot gain a column, so the table is rebuilt and
refilled in Python on start, as a91c4e7b3d02 did, and records format 3. PostgreSQL's index is
not changed.
"""

import json
from collections.abc import Callable

import sqlalchemy as sa
from alembic import op

from exactdocs.retrieval.models import identifier_tokens

revision = "9c3e5a7f1d24"
down_revision = "5b7e2d9c41a6"
branch_labels = None
depends_on = None

_Row = Callable[[int, list[str], str], dict[str, object]]
_TOKENIZER = "tokenize = \"unicode61 tokenchars '-_.'\""
_BEFORE = ("heading", "path", "text", "identifiers")
_AFTER = (*_BEFORE, "heading_words", "path_words", "text_words")


def _rebuild(columns: tuple[str, ...], row: _Row, format_: int) -> None:
    """Recreate the full-text table (the chunk delete trigger stays), refill it, record its format.

    Args:
        columns: The table's columns.
        row: Shapes one chunk's row.
        format_: The format the table is then in.
    """
    if op.get_bind().dialect.name != "sqlite":
        return  # FTS5 is SQLite's; PostgreSQL keeps its own index
    # a rebuild that died left a table in the old columns; `exactdocs reindex` starts over anyway
    op.execute("DROP TRIGGER IF EXISTS retrieval_chunks_search_next_delete")
    op.execute("DROP TABLE IF EXISTS retrieval_search_next")
    op.execute("DROP TABLE retrieval_search")
    op.execute(
        f"CREATE VIRTUAL TABLE retrieval_search USING fts5({', '.join(columns)}, {_TOKENIZER})"
    )
    insert = sa.text(
        f"INSERT INTO retrieval_search (rowid, {', '.join(columns)}) "  # ruff: ignore[suspicious-sql-string-construction]
        f"VALUES (:rowid, {', '.join(':' + c for c in columns)})"
    )
    connection = op.get_bind()
    existing = connection.execute(
        sa.text("SELECT id, heading_path, content FROM retrieval_chunks")
    ).yield_per(500)
    for batch in existing.partitions():
        connection.execute(
            insert, [row(r.id, json.loads(r.heading_path), r.content) for r in batch]
        )
    connection.execute(
        sa.text("UPDATE retrieval_search_format SET format = :format"), {"format": format_}
    )


def _before(rowid: int, heading_path: list[str], content: str) -> dict[str, object]:
    """The row as format 2 shaped it: own heading, ancestors, text, identifiers (frozen).

    Args:
        rowid: The chunk's row ID.
        heading_path: The chunk's headings, outermost first.
        content: The chunk's text.

    Returns:
        The search table's row.
    """
    full = " / ".join(heading_path)
    return {
        "rowid": rowid,
        "heading": heading_path[-1] if heading_path else "",
        "path": " / ".join(heading_path[:-1]),
        "text": content,
        "identifiers": identifier_tokens(f"{full}\n{content}"),
    }


def _after(rowid: int, heading_path: list[str], content: str) -> dict[str, object]:
    """The row as format 3 shapes it: format 2's, then its heading, path and text split (frozen).

    Args:
        rowid: The chunk's row ID.
        heading_path: The chunk's headings, outermost first.
        content: The chunk's text.

    Returns:
        The search table's row.
    """
    row = _before(rowid, heading_path, content)
    return row | {f"{c}_words": identifier_tokens(str(row[c])) for c in ("heading", "path", "text")}


def upgrade() -> None:
    _rebuild(_AFTER, _after, 3)


def downgrade() -> None:
    _rebuild(_BEFORE, _before, 2)
