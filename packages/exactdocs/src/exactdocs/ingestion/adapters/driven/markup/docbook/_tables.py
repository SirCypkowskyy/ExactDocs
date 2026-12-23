"""DocBook tables (CALS and HTML) written as pipe tables.

Each ``tgroup`` is one table. The header rows are the ``thead``'s, else the first row (a pipe
table needs one). A cell's blocks are flattened to one line, and row and column spans are not
followed: a spanned cell takes one column. A table wider than ``_MAX_COLUMNS`` is written as its
rows' text, one item each.
"""

from xml.etree.ElementTree import Element  # ruff: ignore[suspicious-xml-etree-import] - a type

from exactdocs.ingestion.adapters.driven.markup.docbook._context import Context
from exactdocs.ingestion.adapters.driven.markup.docbook._inline import inline
from exactdocs.ingestion.adapters.driven.markup.markdown_writer import table_row
from exactdocs.ingestion.constants._markup import _MAX_COLUMNS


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
        head = [_cells(r, context) for part in group if part.tag == "thead" for r in _rows(part)]
        body = [
            _cells(r, context)
            for part in group
            if part.tag in {"tbody", "tfoot"}
            for r in _rows(part)
        ]
        body += [_cells(r, context) for r in _rows(group)]
        written.extend(_grid(head, body))
    return written


def _rows(part: Element) -> list[Element]:
    """The rows directly in a table part.

    Args:
        part: A ``tgroup``, ``thead``, ``tbody`` or ``tfoot``.

    Returns:
        Its ``row`` (CALS) or ``tr`` (HTML) elements.
    """
    return [c for c in part if c.tag in {"row", "tr"}]


def _cells(row: Element, context: Context) -> list[str]:
    """Write a row's cells as one line of Markdown each, pipes escaped.

    Args:
        row: The row.
        context: The conversion's context.

    Returns:
        The cells.
    """
    cells = (c for c in row if c.tag in {"entry", "entrytbl", "td", "th"})
    return [inline(c, context).replace("|", "\\|") for c in cells]


def _grid(head: list[list[str]], body: list[list[str]]) -> list[str]:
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
    width = max((len(r) for r in rows), default=0)
    if width == 0:
        return []
    if width > _MAX_COLUMNS:
        return ["\n".join(f"- {' · '.join(c for c in r if c)}" for r in rows)]
    lines = [table_row(r + [""] * (width - len(r))) for r in head[:1]]
    lines.append(table_row(["---"] * width))
    lines.extend(table_row(r + [""] * (width - len(r))) for r in head[1:] + body)
    return ["\n".join(lines)]
