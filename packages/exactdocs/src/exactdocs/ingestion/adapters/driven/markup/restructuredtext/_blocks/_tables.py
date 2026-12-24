"""Tables as Markdown."""

from collections.abc import Sequence
from dataclasses import dataclass

from docutils import nodes

from exactdocs.ingestion.adapters.driven.markup.markdown_writer import (
    code_span,
    escape,
    table_row,
)
from exactdocs.ingestion.adapters.driven.markup.restructuredtext._inline import InlineWriter


@dataclass(frozen=True, slots=True, kw_only=True)
class TableWriter:
    """Writes tables as pipe tables."""

    inline: InlineWriter
    """Writes inline content."""

    def write(self, node: nodes.table, level: int) -> list[str]:
        """Write a table as a pipe table; spanned cells are left empty.

        The first row is the header when the table has none (a pipe table needs one).

        Args:
            node: The table.
            level: The section depth.

        Returns:
            The title (if any) and the table.
        """
        del level
        group = node.next_node(nodes.tgroup)
        if not isinstance(group, nodes.tgroup):
            return []
        width = int(group.get("cols", 0)) or 1
        head = [r for t in group.children if isinstance(t, nodes.thead) for r in t.children]
        body = [r for t in group.children if isinstance(t, nodes.tbody) for r in t.children]
        grid = self._grid([*head, *body], width)
        if not grid:
            return []
        lines = [table_row(grid[0]), table_row(["---"] * width), *(table_row(r) for r in grid[1:])]
        title = node.next_node(nodes.title)
        caption = [f"**{self.inline.write(title).strip()}**"] if title is not None else []
        return [*caption, "\n".join(lines)]

    def _grid(self, rows: Sequence[nodes.Node], width: int) -> list[list[str]]:
        """Lay the table's rows out on a grid, honouring row and column spans.

        Args:
            rows: The rows, header first.
            width: How many columns the table has.

        Returns:
            Each row's cells, as Markdown.
        """
        grid: list[list[str]] = []
        spanned: set[tuple[int, int]] = set()
        for r, row in enumerate(rows):
            cells = [""] * width
            column = 0
            for entry in row.children:
                while (r, column) in spanned:
                    column += 1
                if column >= width:
                    break
                cells[column] = self._cell(entry)
                across, down = int(entry.get("morecols", 0)), int(entry.get("morerows", 0))
                spanned |= {
                    (r + dr, column + dc) for dr in range(down + 1) for dc in range(across + 1)
                }
                column += across + 1
            grid.append(cells)
        return grid

    def _cell(self, entry: nodes.Node) -> str:
        """Write a table cell on one line.

        Args:
            entry: The cell.

        Returns:
            Its Markdown, with ``|`` escaped.
        """
        parts: list[str] = []
        for child in entry.children:
            if isinstance(child, nodes.paragraph):
                parts.append(self.inline.write(child))
            elif isinstance(child, nodes.literal_block):
                parts.append(code_span(child.astext()))
            elif isinstance(child, nodes.bullet_list | nodes.enumerated_list):
                parts.append("; ".join(escape(i.astext()) for i in child.children))
            else:
                parts.append(escape(child.astext()))
        return " ".join(p.strip() for p in parts if p.strip()).replace("|", "\\|")
