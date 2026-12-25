"""DocBook tables (#1107): each cell in the columns and rows it spans, as one pipe table."""

import time
from textwrap import dedent

import pytest

from exactdocs.ingestion.adapters.driven.markup.docbook import DocBookConverter
from exactdocs.ingestion.constants._markup import _MAX_COLUMNS
from exactdocs.ingestion.models import ConvertedArticle, IncludeRefused


class Files:
    """A fake ``IncludedFiles`` that refuses everything."""

    def read(self, path: str) -> str | IncludeRefused:
        del path
        return IncludeRefused(reason="not in the imported files")


def converted(table: str) -> ConvertedArticle:
    source = f"<sect1><title>T</title>{dedent(table)}</sect1>"
    result = DocBookConverter().convert("doc/a.sgml", source, Files())
    assert isinstance(result, ConvertedArticle), result
    return result


def grid(table: str) -> list[list[str]]:
    """The cells of the pipe table a ``tgroup``'s or an HTML table's content becomes."""
    lines = converted(table).body.split("\n\n")[1].strip().split("\n")
    assert set(lines.pop(1)) <= set("| -")
    return [[cell.strip() for cell in line[1:-1].split("|")] for line in lines]


def tgroup(content: str) -> list[list[str]]:
    return grid(f"<informaltable><tgroup cols='4'>{content}</tgroup></informaltable>")


def row(*cells: str) -> str:
    """A row of ``entry`` elements, each given as ``text`` or ``attributes|text``."""
    entries = (f"<entry {a}>{t}</entry>" for a, _, t in (c.rpartition("|") for c in cells))
    return f"<row>{''.join(entries)}</row>"


COLUMNS = "".join(f'<colspec colname="c{n}"/>' for n in range(1, 5))
HEAD = f"<thead>{row('A', 'B', 'C', 'D')}</thead>"


def test_the_policy_table_reads_as_in_the_rendered_page() -> None:
    written = tgroup(f"""
        <colspec colnum="4" colname="update-using"/>
        <colspec colnum="5" colname="update-check"/>
        <spanspec namest="update-using" nameend="update-check" spanname="update"/>
        <thead>
          {row('morerows="1"|Command', "SELECT", "INSERT", 'spanname="update"|UPDATE', "DELETE")}
          {row("USING", "WITH CHECK", "USING", "WITH CHECK", "USING")}
        </thead>
        <tbody>{row("DELETE", "Filter", "-", "-", "-", "Filter")}</tbody>
    """)

    assert written == [
        ["Command", "SELECT", "INSERT", "UPDATE", "", "DELETE"],
        ["", "USING", "WITH CHECK", "USING", "WITH CHECK", "USING"],
        ["DELETE", "Filter", "-", "-", "-", "Filter"],
    ]


@pytest.mark.parametrize(
    ("cells", "expected"),
    [
        (['namest="c2" nameend="c3"|x', "y"], ["", "x", "", "y"]),
        (["a", 'namest="c2" nameend="c3"|x', "y"], ["a", "x", "", "y"]),
        (['spanname="mid"|x', "y"], ["", "x", "", "y"]),
        (['colname="c3"|x', "y"], ["", "", "x", "y"]),
        (["a", 'colname="c1"|x', "y"], ["a", "x", "y", ""]),  # a column passed is not gone back to
        (['namest="c3" nameend="c2"|x', "y"], ["", "", "x", "y"]),
        (['namest="none" nameend="c3"|x', "y"], ["x", "y", "", ""]),
        (['spanname="none"|x', "y"], ["x", "y", "", ""]),
        (['namest="c2" nameend="none"|x', "y"], ["", "x", "y", ""]),
    ],
    ids=[
        "namest-nameend", "after-a-cell", "spanname", "colname", "a-column-passed", "reversed",
        "unknown-start", "unknown-span", "unknown-end",
    ],
)  # fmt: skip
def test_a_cell_sits_in_the_columns_it_names(cells: list[str], expected: list[str]) -> None:
    spans = '<spanspec spanname="mid" namest="c2" nameend="c3"/>'
    written = tgroup(f"{COLUMNS}{spans}{HEAD}<tbody>{row(*cells)}</tbody>")

    assert written == [["A", "B", "C", "D"], expected]


def test_columns_without_a_number_follow_the_one_before() -> None:
    specs = '<colspec/><colspec colname="b"/><colspec colnum="4" colname="d"/>'
    written = tgroup(f"{specs}{HEAD}<tbody>{row('colname="b"|x', 'colname="d"|y')}</tbody>")

    assert written[1] == ["", "x", "", "y"]


def test_a_cell_over_several_rows_moves_the_cells_beside_it() -> None:
    body = [
        row('morerows="2"|a', "b", 'morerows="1" namest="c3" nameend="c4"|c'),
        row("d"),
        row("e", "f", "g"),
        row("h", "i"),
    ]
    written = tgroup(f"{COLUMNS}{HEAD}<tbody>{''.join(body)}</tbody>")

    assert written[1:] == [
        ["a", "b", "c", ""],
        ["", "d", "", ""],
        ["", "e", "f", "g"],
        ["h", "i", "", ""],
    ]


def test_a_span_ends_with_its_part_and_each_group_has_its_own_columns() -> None:
    head = f"<thead>{row('morerows="9"|A', 'B')}</thead>"
    other = '<colspec colname="c1" colnum="2"/>'
    body = f"<tbody>{row('colname="c1"|x', 'y')}</tbody>"
    written = converted(
        f"<informaltable><tgroup cols='2'>{COLUMNS}{head}{body}</tgroup>"
        f"<tgroup cols='3'>{other}{head}{body}</tgroup></informaltable>"
    ).body

    assert "| A | B |\n| --- | --- |\n| x | y |\n\n" in written
    assert "| A | B |  |\n| --- | --- | --- |\n|  | x | y |" in written


def test_a_head_may_name_its_own_columns() -> None:
    head = f'<thead><colspec colname="c1" colnum="2"/>{row('colname="c1"|A')}</thead>'
    written = tgroup(f"{COLUMNS}{head}<tbody>{row('colname="c1"|x', 'y')}</tbody>")

    assert written == [["", "A"], ["x", "y"]]


def test_an_html_table_keeps_its_spans() -> None:
    written = grid("""
        <informaltable>
          <thead><tr><th rowspan="2">A</th><th colspan="2">B</th><th>C</th></tr>
          <tr><th>b1</th><th>b2</th></tr></thead>
          <tbody><tr><td colspan="50%">x</td><td rowspan="0">y</td></tr></tbody>
        </informaltable>
    """)

    assert written == [["A", "B", "", "C"], ["", "b1", "b2", ""], ["x", "y", "", ""]]


def test_a_table_in_a_cell_is_one_cell_s_text_in_its_column() -> None:
    inner = "<colspec colname='c1' colnum='9'/><tbody><row><entry>in</entry></row></tbody>"
    entry = f'<entrytbl cols="1" namest="c2" nameend="c3">{inner}</entrytbl>'
    written = tgroup(f"{COLUMNS}{HEAD}<tbody><row>{entry}<entry>y</entry></row></tbody>")

    assert written[1] == ["", "in", "", "y"]


# Untrusted numbers


@pytest.mark.parametrize("number", ["999999999", "9" * 5_000, "-1", "\u00b2", "\u0663", "", "1e9"])
def test_no_number_of_a_table_breaks_it_or_loses_text(number: str) -> None:
    specs = f'<colspec colname="far" colnum="{number}"/>'
    cells = row(f'morerows="{number}"|one', 'colname="far"|two') + row("three")
    started = time.process_time()
    written = converted(
        f"<informaltable><tgroup cols='{number}'>{specs}<tbody>{cells}</tbody></tgroup>"
        f"</informaltable><informaltable><tr><td colspan='{number}'"
        f" rowspan='{number}'>four</td><td>five</td></tr></informaltable>"
    ).body

    assert time.process_time() - started < 1
    assert len(written) < 1_000
    assert all(text in written for text in ("one", "two", "three", "four", "five"))


def test_a_cell_past_the_widest_table_makes_it_a_list_of_its_rows() -> None:
    specs = f'<colspec colname="far" colnum="{_MAX_COLUMNS + 1}"/>'
    written = converted(
        f"<informaltable><tgroup cols='2'>{specs}<tbody>{row('a', 'colname="far"|b')}</tbody>"
        "</tgroup></informaltable>"
    ).body

    assert "- a · b" in written


_WIDE = f"namest='c1' nameend='c{_MAX_COLUMNS}'"


@pytest.mark.parametrize(
    ("specs", "rows"),
    [
        (0, "<row><entry morerows='999999999'>x</entry></row>" * 40_000),
        (_MAX_COLUMNS, f"<row><entry morerows='999999999' {_WIDE}>x</entry></row>" * 20_000),
        (40_000, "<row><entry colname='c39999'>x</entry></row>" * 20_000),
        (0, "<row>" + "<entry morerows='999999999'>x</entry>" * 40_000 + "</row>"),
        (_MAX_COLUMNS, f"<row>{f'<entry morerows="9" {_WIDE}>x</entry>' * 20_000}</row>"),
    ],
    ids=["tall", "tall-and-wide", "many-columns", "one-row", "one-row-of-wide-cells"],
)
def test_spans_are_followed_in_linear_time(specs: int, rows: str) -> None:
    columns = "".join(f"<colspec colname='c{n}'/>" for n in range(1, specs + 1))
    started = time.process_time()
    written = converted(
        f"<informaltable><tgroup cols='1'>{columns}<tbody>{rows}</tbody></tgroup></informaltable>"
    ).body

    assert time.process_time() - started < 10
    assert written.count("x") == rows.count(">x<")
