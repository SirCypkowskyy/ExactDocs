"""DocBook tables (CALS and HTML) written as pipe tables.

Each ``tgroup`` is one table. The header rows are the ``thead``'s, else the first row (a pipe
table needs one). A cell's blocks are flattened to one line. A pipe table has no merged cells: the
text of one that spans columns or rows is in the first of them, and the others stay empty, as in
the other markups' tables. A table wider than ``_MAX_COLUMNS`` is written as its rows' text, one
item each.
"""

from xml.etree.ElementTree import Element  # ruff: ignore[suspicious-xml-etree-import] - a type

from exactdocs.ingestion.adapters.driven.markup.docbook._context import Context
from exactdocs.ingestion.adapters.driven.markup.docbook._inline import inline
from exactdocs.ingestion.adapters.driven.markup.docbook._tables._spans import (
    column_names,
    placed,
    span_names,
)
from exactdocs.ingestion.adapters.driven.markup.markdown_writer import table_row
from exactdocs.ingestion.constants._markup import _MAX_COLUMNS

type _Row = list[tuple[int, str]]
"""A row's cells: the column each starts in, counted from 1, and its Markdown."""


def table(element: Element, context: Context) -> list[str]:
    """Write a ``table`` or ``informaltable``, after its title in bold.

    Args:
        element: The table.
        context: The conversion's context.

    Returns:
        The blocks.
    """
    title = element.find("title")
    text = inline(title, context) if title is not None else ""
    written = [f"**{text}**"] if text else []
    groups = [c for c in element if c.tag == "tgroup"] or [element]
    for group in groups:
        columns, spans = column_names(group), span_names(group)
        head: list[_Row] = []
        body: list[_Row] = []
        for part in (*(c for c in group if c.tag in {"thead", "tbody", "tfoot"}), group):
            rows = [c for c in part if c.tag in {"row", "tr"}]
            (head if part.tag == "thead" else body).extend(
                [(column, inline(c, context).replace("|", "\\|")) for column, c in cells]
                for cells in placed(rows, column_names(part) or columns, spans)
            )
        written.extend(_grid(head, body))
    return written


def _grid(head: list[_Row], body: list[_Row]) -> list[str]:
    """Write rows as a pipe table, or as a list when there are too many columns.

    Args:
        head: The header rows.
        body: The other rows.

    Returns:
        The table as one block, or none for a table without rows.
    """
    if not head and body:
        head, body = body[:1], body[1:]
    rows = head + body
    width = max((column for row in rows for column, _ in row), default=0)
    if width == 0:
        return []
    if width > _MAX_COLUMNS:
        return ["\n".join(f"- {' · '.join(text for _, text in row if text)}" for row in rows)]
    lines = [_line(row, width) for row in rows]
    return ["\n".join([lines[0], table_row(["---"] * width), *lines[1:]])]


def _line(row: _Row, width: int) -> str:
    """Write one row, the columns no cell starts in empty.

    Args:
        row: The row's cells.
        width: How many columns the table has.

    Returns:
        The row.
    """
    cells = [""] * width
    for column, text in row:
        cells[column - 1] = text
    return table_row(cells)
