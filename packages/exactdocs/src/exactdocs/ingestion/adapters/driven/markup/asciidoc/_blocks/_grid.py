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


def cell_rows(cells: Sequence[tuple[str, int, int]], width: int) -> list[list[str]]:
    """Lay cells out on rows of ``width`` columns, honouring their spans.

    Args:
        cells: Each cell's Markdown, columns spanned and rows spanned.
        width: How many columns the table has.

    Returns:
        The rows.
    """
    grid: list[list[str]] = []
    spanned: set[tuple[int, int]] = set()
    row = column = 0
    for text, across, down in cells:
        while (row, column) in spanned or column >= width:
            row, column = (row + 1, 0) if column + 1 >= width else (row, column + 1)
        while len(grid) <= row:
            grid.append([""] * width)
        grid[row][column] = text
        wide, tall = min(across, width - column), min(down, len(cells))  # the rest is outside
        spanned |= {(row + r, column + c) for r in range(tall) for c in range(wide)}
    return grid
