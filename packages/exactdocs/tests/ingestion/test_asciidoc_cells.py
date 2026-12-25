"""The specifier before an AsciiDoc cell, and the letters that are only text (#1186)."""

import pytest

from exactdocs.ingestion.adapters.driven.markup.asciidoc import AsciiDocConverter
from exactdocs.ingestion.models import IncludeRefused


class NoFiles:
    """An ``IncludedFiles`` that has none."""

    def read(self, path: str) -> IncludeRefused:
        del path
        return IncludeRefused(reason="not among the imported files")


def rows(table: str, columns: int = 2) -> list[str]:
    """The table's rows as Markdown, the line under the header left out."""
    source = f"[cols={columns}]\n|===\n{table}\n|===\n"
    lines = AsciiDocConverter().convert("a.adoc", source, NoFiles()).body.splitlines()
    return [lines[0], *lines[2:]]


@pytest.mark.parametrize("letter", "adehlmsv")
def test_a_cell_of_one_style_letter_keeps_it(letter: str) -> None:
    assert rows(f"|x |{letter}\n|y |z") == [f"| x | {letter} |", "| y | z |"]
    assert rows(f"|{letter}|x\n|y |z") == [f"| {letter} | x |", "| y | z |"]
    assert rows(f"|x |{letter} |y |z") == [f"| x | {letter} |", "| y | z |"]


@pytest.mark.parametrize("end", ["plan a", "2+", "^", "3*", ".2+", "x 2+"])
def test_text_at_the_end_of_a_line_is_no_specifier(end: str) -> None:
    (first, second) = rows(f"|x |{end}\n|y |z")
    assert first.replace("\\", "") == f"| x | {end} |"
    assert second == "| y | z |"


def test_a_plus_sign_needs_a_number_to_be_a_span() -> None:
    assert rows("| +|b") == ["| \\+ | b |"]


@pytest.mark.parametrize(
    ("table", "expected"),
    [
        ("|x m|y", "| x | `y` |"),
        ("|x\tm|y", "| x | `y` |"),
        ("m|x |y", "| `x` | y |"),
        ("  m|x |y", "| `x` | y |"),
        ("|x\nm|y", "| x | `y` |"),
        ("|x\n  m|y", "| x | `y` |"),
        ("| m|y", "|  | `y` |"),
        ("|x ^.>m|y", "| x | `y` |"),
        ("2+m|x", "| `x` |  |"),
    ],
)
def test_a_specifier_follows_white_space_or_starts_a_line(table: str, expected: str) -> None:
    assert rows(table) == [expected]
