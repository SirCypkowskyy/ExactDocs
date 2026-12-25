"""The columns and rows of an AsciiDoc table."""

import re
from collections.abc import Sequence

from exactdocs.ingestion.constants._asciidoc import _COLUMNS


def column_count(columns: str) -> int:
    """How many columns a ``cols`` attribute names (``3*`` counts three).

    Args:
        columns: The attribute.

    Returns:
        The count (0 when it names none).
    """
    if not columns.strip():
        return 0
    if columns.strip().isdecimal():
        return int(columns.strip())
    count = 0
    for entry in re.split(r"[,;]", columns):
        found = _COLUMNS.match(entry)
        count += int(found[1]) if found and found[1] else 1
    return count


def cell_places(cells: Sequence[tuple[str, int, int]], width: int) -> list[tuple[int, int]]:
    """Find each cell's place on rows of ``width`` columns, honouring the spans.

    Args:
        cells: Each cell's Markdown, columns spanned and rows spanned.
        width: How many columns the table has.

    Returns:
        Each cell's row and column, in order.
    """
    places: list[tuple[int, int]] = []
    free = [0] * width  # each column's first row that no span covers
    row = column = 0
    for _, across, down in cells:
        while free[column] > row:
            column += 1
            if column == width:
                row, column = max(row + 1, min(free)), 0
        places.append((row, column))
        until = row + min(down, len(cells))  # the rest is outside
        for covered in range(column, min(column + across, width)):
            free[covered] = max(free[covered], until)
    return places


def cell_rows(
    cells: Sequence[tuple[str, int, int]], places: Sequence[tuple[int, int]], width: int
) -> list[list[str]]:
    """Write cells on rows of ``width`` columns; what a span covers stays empty.

    Args:
        cells: Each cell's Markdown, columns spanned and rows spanned.
        places: Each cell's row and column, in order.
        width: How many columns the table has.

    Returns:
        The rows.
    """
    grid = [[""] * width for _ in range(places[-1][0] + 1 if places else 0)]
    for (text, _, _), (row, column) in zip(cells, places, strict=True):
        grid[row][column] = text
    return grid
