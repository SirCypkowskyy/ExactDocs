"""Where the cells of a DocBook table sit: their columns, and the rows cells above them cover.

A cell names its columns (``namest`` and ``nameend``, a ``spanname``, a ``colname``) or takes the
next free one. ``colspec`` gives the columns their names and ``spanspec`` the spans theirs. An HTML
cell only says how many columns and rows it takes. Every number comes from the file, so no work
here grows with one: a span is followed as far as the widest table that is written as a table.
"""

from collections.abc import Iterator, Mapping, Sequence
from xml.etree.ElementTree import Element  # ruff: ignore[suspicious-xml-etree-import] - a type

from exactdocs.ingestion.adapters.driven.markup.docbook._attributes import number
from exactdocs.ingestion.constants._markup import _CELLS, _MAX_COLUMNS


def column_names(part: Element) -> dict[str, int]:
    """Read the names a table's ``colspec`` elements give its columns, counted from 1.

    Args:
        part: The ``tgroup``, or a ``thead`` with columns of its own.

    Returns:
        Each name's column, the first of a name that repeats.
    """
    names: dict[str, int] = {}
    column = 0
    for spec in part.iterfind("colspec"):
        column = number(spec.get("colnum", ""), 0) or column + 1
        if name := spec.get("colname"):
            names.setdefault(name, column)
    return names


def span_names(group: Element) -> dict[str, tuple[str, str]]:
    """Read the spans a table group names with ``spanspec``.

    Args:
        group: The ``tgroup``.

    Returns:
        The names of each span's first and last column.
    """
    return {
        spec.get("spanname", ""): (spec.get("namest", ""), spec.get("nameend", ""))
        for spec in group.iterfind("spanspec")
    }


def placed(
    rows: Sequence[Element], columns: Mapping[str, int], spans: Mapping[str, tuple[str, str]]
) -> Iterator[list[tuple[int, Element]]]:
    """Find the column each cell starts in, in the rows of one part of a table.

    A cell never goes back: one that names a column already passed or covered takes the next free
    one, so two cells never share a place and no text is lost.

    Args:
        rows: The part's rows; a row span ends with them.
        columns: The columns' names.
        spans: The spans' names.

    Yields:
        Each row's cells with their first column, counted from 1.
    """
    covered: dict[int, int] = {}  # the last row that a cell above covers, by column
    for index, row in enumerate(rows):
        cells: list[tuple[int, Element]] = []
        free = 1
        for cell in (c for c in row if c.tag in _CELLS):
            named, wide = _extent(cell, columns, spans)
            first = max(free, named)
            while covered.get(first, -1) >= index:
                first += 1
            cells.append((first, cell))
            free = first + wide
            more = number(cell.get("morerows", ""), 0) or number(cell.get("rowspan", ""), 1) - 1
            if more > 0:
                covered.update(
                    dict.fromkeys(range(first, min(free, _MAX_COLUMNS + 1)), index + more)
                )
        yield cells


def _extent(
    cell: Element, columns: Mapping[str, int], spans: Mapping[str, tuple[str, str]]
) -> tuple[int, int]:
    """Read the columns a cell asks for.

    Args:
        cell: The cell.
        columns: The columns' names.
        spans: The spans' names.

    Returns:
        The first column (0 when it names none that exists), and how many it spans.
    """
    own = (cell.get("namest", ""), cell.get("nameend", ""))
    start, end = spans.get(cell.get("spanname", ""), own)
    first = columns.get(start) or columns.get(cell.get("colname", ""), 0)
    if first:
        return first, max(columns.get(end, 0) - first + 1, 1)
    return 0, max(number(cell.get("colspan", ""), 1), 1)
