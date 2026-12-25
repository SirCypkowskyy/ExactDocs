"""AsciiDoc tables (``|===``, CSV, DSV) as Markdown pipe tables."""

import csv
import re
from dataclasses import dataclass
from typing import Literal

from exactdocs.ingestion.adapters.driven.markup.asciidoc._blocks._grid import (
    cell_places,
    cell_rows,
    column_count,
)
from exactdocs.ingestion.adapters.driven.markup.asciidoc._blocks._pending import Pending
from exactdocs.ingestion.adapters.driven.markup.asciidoc._blocks._render import Render
from exactdocs.ingestion.adapters.driven.markup.asciidoc._context import Context
from exactdocs.ingestion.adapters.driven.markup.asciidoc._inline import InlineWriter
from exactdocs.ingestion.adapters.driven.markup.markdown_writer import code_span, fence, table_row
from exactdocs.ingestion.constants._asciidoc import _CELL_SPECIFIER, _MAX_COLUMNS


@dataclass(frozen=True, slots=True, kw_only=True)
class TableWriter:
    """Writes tables as pipe tables."""

    context: Context
    """The conversion's context."""
    inline: InlineWriter
    """Writes the cells' text."""
    render: Render
    """Writes the content of an AsciiDoc cell as blocks."""

    def write(
        self, kind: Literal["|", "!", ",", ":"], inner: list[str], pending: Pending, depth: int
    ) -> list[str]:
        """Write a table as a pipe table; spanned cells are left empty.

        The first row is the header when the table names none (a pipe table needs one).

        Args:
            kind: The delimiter's first character: ``|`` or ``!`` (cells), ``,`` (CSV),
                ``:`` (DSV).
            inner: The lines between the delimiters.
            pending: The table's attributes (``cols``, ``options``, ``format``, ``separator``).
            depth: How deep in delimited blocks and lists this is.

        Returns:
            The table.
        """
        named = pending.named
        form = named.get("format", {",": "csv", ":": "dsv"}.get(kind, "psv"))
        separator = named.get("separator", {"csv": ",", "dsv": ":", "tsv": "\t"}.get(form, kind))
        first = next((n for n, x in enumerate(inner) if x.strip()), None)
        if first is None:
            return []
        rows: list[list[str]] = []
        if form in {"csv", "tsv", "dsv"}:
            rows = self._delimited_rows(inner, form, separator)
            width = max((len(r) for r in rows), default=0)
        else:
            width = column_count(named.get("cols", "")) or len(
                self._cells(inner[first], separator, depth)[0]
            )
        if width > _MAX_COLUMNS:
            self.context.notes.append(f"table wider than {_MAX_COLUMNS} columns, kept as text")
            return [fence("\n".join(inner), "asciidoc")]
        if form in {"csv", "tsv", "dsv"}:
            fits = self._fits(inner, len(rows), width)
            grid = [[*r, *[""] * (width - len(r))] for r in rows] if fits else []
        else:
            width = width or 1
            cells, repeated = self._cells("\n".join(inner[first:]), separator, depth)
            places = cell_places(cells, width)
            fits = self._fits(inner, places[-1][0] + 1 if places else 0, width, repeated)
            grid = cell_rows(cells, places, width) if fits else []
        if not fits:
            return [fence("\n".join(inner), "asciidoc")]
        if not grid:
            return []
        width = len(grid[0])
        lines = [table_row(grid[0]), table_row(["---"] * width), *(table_row(r) for r in grid[1:])]
        return ["\n".join(lines)]

    def _fits(self, inner: list[str], height: int, width: int, repeated: int = 0) -> bool:
        """Take what a table writes beyond its source off the article's budget.

        Args:
            inner: The lines between the delimiters.
            height: How many rows the table has.
            width: How many columns the table has.
            repeated: How many characters its repeated cells add.

        Returns:
            Whether the table may be written.
        """
        empty = height * (len(table_row([""] * width)) + 1) - sum(map(len, inner))
        return self.context.spend(repeated, "repeated table cells") and self.context.spend(
            max(empty, 0), "empty table cells"
        )

    def _delimited_rows(
        self, inner: list[str], form: Literal["csv", "tsv", "dsv"], separator: str
    ) -> list[list[str]]:
        """Read the rows of a CSV, TSV or DSV table.

        Args:
            inner: The lines between the delimiters.
            form: ``csv``, ``tsv`` or ``dsv``.
            separator: The cell separator.

        Returns:
            The rows' cells, as Markdown.
        """
        text = [x for x in inner if x.strip()]
        if form == "dsv":
            rows = [re.split(rf"(?<!\\){re.escape(separator)}", x) for x in text]
        else:
            rows = list(csv.reader(text, delimiter=separator[:1] or ","))
        return [[self.inline.write(c.strip()).replace("|", "\\|") for c in r] for r in rows]

    def _cells(
        self, text: str, separator: str, depth: int
    ) -> tuple[list[tuple[str, int, int]], int]:
        """Read a table's cells, with their spans.

        Args:
            text: The table's content.
            separator: The cell separator: the table's ``separator`` attribute (any text), or its
                delimiter's first character.
            depth: How deep in delimited blocks and lists this is.

        Returns:
            Each cell's Markdown, columns spanned and rows spanned; then how many characters the
            repeated ones add.
        """
        # the newline: the first specifier starts a line, like those of the lines after it
        parts = re.split(rf"(?<!\\){re.escape(separator)}", f"\n{text}")
        cells: list[tuple[str, int, int]] = []
        repeated = 0
        specifier: re.Match[str] | None = None
        for n, part in enumerate(parts):
            following = _CELL_SPECIFIER.search(part) if n < len(parts) - 1 else None
            body = part[: following.start()] if following and following[0] else part
            if n > 0:
                style = specifier[0][-1:] if specifier and specifier[0] else ""
                written = self._cell(body, style, depth)
                repeat = min(int(specifier[1]), _MAX_COLUMNS) if specifier and specifier[1] else 1
                across = int(specifier[2]) if specifier and specifier[2] else 1
                down = int(specifier[3]) if specifier and specifier[3] else 1
                cells.extend([(written, across, down)] * repeat)
                repeated += len(table_row([written])) * (repeat - 1)
            specifier = following
        return cells, repeated

    def _cell(self, text: str, style: str, depth: int) -> str:
        """Write a table cell on one line.

        Args:
            text: Its text.
            style: Its style (``a``: AsciiDoc blocks; ``l``, ``m``: literal; others: text).
            depth: How deep in delimited blocks and lists this is.

        Returns:
            Its Markdown, with ``|`` escaped.
        """
        text = text.replace(r"\|", "|").strip()
        if style == "a":
            blocks = self.render(text.split("\n"), depth + 1)
            written = " ".join(b.replace("\n", " ") for b in blocks)
        elif style in {"l", "m"}:
            written = code_span(text)
        else:
            paragraphs = re.split(r"\n\s*\n", text)
            written = " ".join(
                self.inline.text(p.split("\n")).replace("\n", " ") for p in paragraphs
            )
        return written.replace("|", "\\|")
