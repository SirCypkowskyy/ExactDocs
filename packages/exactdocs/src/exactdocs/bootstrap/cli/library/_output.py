"""Write terminal-safe text, progress, tables and JSON."""

import json
import sys
from collections.abc import Sequence

from exactdocs.bootstrap.cli.client import printable


def dump(data: object) -> None:
    """Print ``data`` as JSON for scripts.

    Args:
        data: Anything ``json.dumps`` takes.
    """
    sys.stdout.write(json.dumps(data, indent=2) + "\n")


def say(text: str) -> None:
    """Print one line of human output.

    Args:
        text: The line, made printable first.
    """
    sys.stdout.write(printable(text) + "\n")


def table(headers: Sequence[str], rows: Sequence[Sequence[str]]) -> str:
    """Render left-aligned columns; cells are made printable first.

    Args:
        headers: The column headers.
        rows: The rows, one cell per header.

    Returns:
        The table's lines, without trailing spaces.
    """
    cells = [[printable(c) for c in row] for row in [headers, *rows]]
    widths = [max(len(row[i]) for row in cells) for i in range(len(headers))]
    return "\n".join(
        "  ".join(c.ljust(w) for c, w in zip(row, widths, strict=True)).rstrip() for row in cells
    )


def say_table(headers: Sequence[str], rows: Sequence[Sequence[str]]) -> None:
    """Print a table, one line per row.

    Not through ``say``: it drops every control character, the newlines between the rows too
    (#423). ``table`` has already made each cell printable.

    Args:
        headers: The column headers.
        rows: The rows, one cell per header.
    """
    sys.stdout.write(table(headers, rows) + "\n")


def to_stderr(line: str) -> None:
    """Progress goes to stderr so ``--json`` output on stdout stays parseable.

    Args:
        line: The line, made printable first.
    """
    sys.stderr.write(printable(line) + "\n")
