"""Tables stay in proportion to their source, and ordinary ones are written in full."""

import time

import pytest

from exactdocs.ingestion.adapters.driven.markup.asciidoc import AsciiDocConverter
from exactdocs.ingestion.adapters.driven.markup.restructuredtext import RestructuredTextConverter
from exactdocs.ingestion.models import ConvertedArticle, IncludeRefused

type Converter = AsciiDocConverter | RestructuredTextConverter


class NoFiles:
    """An ``IncludedFiles`` that has none."""

    def read(self, path: str) -> IncludeRefused:
        del path
        return IncludeRefused(reason="not among the imported files")


def convert(source: str, converter: Converter | None = None) -> ConvertedArticle:
    return (converter or AsciiDocConverter()).convert("a.adoc", source, NoFiles())


def rst(source: str) -> ConvertedArticle:
    return convert(source, RestructuredTextConverter())


def test_overlapping_spans_place_the_cells_around_them() -> None:
    source = "[cols=3]\n|===\n|n .3+|o |p\n2.2+|q |r\n|t |u\n.2+|w |x\n|===\n"
    assert convert(source).body == (
        "| n | o | p |\n| --- | --- | --- |\n| q |  | r |\n|  |  | t |\n| u | w | x |\n"
    )


def test_rows_a_span_covers_completely_stay_empty() -> None:
    source = "[cols=2]\n|===\n2.3+|a |b |c\n|===\n"
    assert convert(source).body == "| a |  |\n| --- | --- |\n|  |  |\n|  |  |\n| b | c |\n"


def test_a_repeated_cell_and_short_rows_are_filled_in() -> None:
    assert convert("[cols=3]\n|===\n3*|x\n|===\n").body == "| x | x | x |\n| --- | --- | --- |\n"
    assert convert(",===\na,b,c\nd\n,===\n").body.endswith("| d |  |  |\n")
    text = rst(".. csv-table::\n\n   a,b,c\n   d\n").body
    assert text.splitlines()[-1].replace(" ", "") == "|d|||"


@pytest.mark.parametrize(
    ("source", "said"),
    [
        ("[cols=1]\n|===\n" + ".99999+|x\n" * 900 + "|===\n", "empty table cells"),
        (",===\n" + "," * 63 + "\n" + "a\n" * 15_000 + ",===\n", "empty table cells"),
        ("[cols=1]\n|===\n" + f"64*|{'x' * 1000}\n" * 40 + "|===\n", "repeated table cells"),
    ],
    ids=["row spans", "short rows", "repeated cells"],
)
def test_an_asciidoc_table_past_the_budget_is_kept_as_text(source: str, said: str) -> None:
    converted = convert(f"== Title\n\n{source}\nafter\n")
    assert converted.body.startswith("## Title\n\n```asciidoc\n")
    assert converted.body.endswith("```\n\nafter\n")
    assert len(converted.body) < len(source) + 100
    assert f"{said} past" in converted.problems[0]


def test_repeats_inside_repeated_cells_share_one_budget() -> None:
    inner = "!===\n" + "64*!" + "x" * 200 + "\n!===\n"
    converted = convert("[cols=1]\n|===\n" + f"64*a|\n{inner}" * 4 + "|===\n")
    assert len(converted.body) < 2.2 * 2**20
    assert "repeated table cells past" in converted.problems[0]


@pytest.mark.parametrize(
    ("source", "said"),
    [
        (".. csv-table::\n\n   " + "," * 200 + "\n" + "   a\n" * 200, "empty table cells"),
        ("= " * 200 + "\n" + "a\n" * 200 + "= " * 200 + "\n", "empty table cells"),
        (
            "- item\n\n"
            "  " + "= " * 1500 + "\n" + ("  " + "a " * 1500 + "\n") * 8 + "  " + "= " * 1500 + "\n",
            "wide tables",
        ),
        (("+-" * 1500 + "+\n" + "|a" * 1500 + "|\n") * 4 + "+-" * 1500 + "+\n", "wide tables"),
    ],
    ids=["csv short rows", "simple short rows", "wide simple table in a list", "wide grid table"],
)
def test_a_restructuredtext_table_past_the_budget_is_kept_as_text(source: str, said: str) -> None:
    converted = rst(f"Title\n=====\n\n{source}\nafter\n")
    assert converted.body.startswith("# Title\n")
    assert "```rst\n" in converted.body
    assert converted.body.endswith("after\n")
    assert len(converted.body) < 1.5 * len(source) + 100
    assert f"{said} past" in converted.problems[0]


def test_a_table_wider_than_usual_is_still_a_table() -> None:
    border = "=== " * 100 + "\n"
    converted = rst(border + "a   " * 100 + "\n" + border + ("b   " * 100 + "\n") * 20 + border)
    assert converted.body.startswith("| a | a |")
    assert not converted.problems


@pytest.mark.parametrize(
    ("converter", "source"),
    [
        (AsciiDocConverter(), "[cols=64*]\n|===\n" + "64.99999+|x\n" * 20_000 + "|===\n"),
        (AsciiDocConverter(), "[cols=1]\n|===\n" + "64*.99999+|x\n" * 2_000 + "|===\n"),
        (RestructuredTextConverter(), "= " * 5_000 + "\n" + "a\n" * 5_000 + "= " * 5_000 + "\n"),
        (
            RestructuredTextConverter(),
            "+-" * 5_000 + "+\n" + "|a" * 5_000 + "|\n" + "+-" * 5_000 + "+\n",
        ),
    ],
    ids=["spans", "repeated spans", "simple table", "grid table"],
)
def test_tables_are_read_in_linear_time(converter: Converter, source: str) -> None:
    started = time.process_time()
    converted = convert(source, converter)
    assert time.process_time() - started < 5
    assert len(converted.body) < 2 * len(source) + 100
