"""DocFX includes (#1201): what a directive becomes, and what leaves it as it is."""

import time
from collections.abc import Mapping

import pytest

from exactdocs.ingestion.adapters.driven.markup.docfx import DocfxIncludes
from exactdocs.ingestion.constants import MAX_INCLUDE_DEPTH, MAX_INCLUDES
from exactdocs.ingestion.models import ExpandedSource, IncludeRefused

PAGE = "articles/storage/keys.md"
PART = "articles/includes/part.md"
DIRECTIVE = "[!INCLUDE [part](../includes/part.md)]"


class Files:
    """A fake ``IncludedFiles``: the given files, everything else refused."""

    def __init__(self, files: Mapping[str, str]) -> None:
        self.files = files
        self.asked = 0

    def read(self, path: str) -> str | IncludeRefused:
        self.asked += 1
        if path in self.files:
            return self.files[path]
        return IncludeRefused(reason="not among the imported files")


def expand(source: str, files: Mapping[str, str] | None = None) -> ExpandedSource:
    expanded = DocfxIncludes().expand(PAGE, source, Files(files or {}))
    assert expanded is not None
    return expanded


def test_an_article_without_a_directive_is_left_alone() -> None:
    assert DocfxIncludes().expand(PAGE, "# Keys\n\n[part](part.md)\n", Files({})) is None


@pytest.mark.parametrize(
    "directive",
    [
        DIRECTIVE,
        "[!include[](../includes/part.md)]",
        '[!INCLUDE [a title](../includes/part.md "hover")]',
        "[!INCLUDE [part](~/articles/includes/part.md)]",
        "[!INCLUDE [part](/articles/includes/part.md)]",
    ],
)
def test_a_block_include_becomes_the_file_without_its_front_matter(directive: str) -> None:
    part = "---\nms.topic: include\n---\n\nFirst.\r\n\r\n1. Second.\r\n"

    expanded = expand(f"---\ntitle: Keys\n---\n# Keys\n\n{directive}\n\nEnd.\n", {PART: part})

    assert expanded.text == "---\ntitle: Keys\n---\n# Keys\n\nFirst.\n\n1. Second.\n\nEnd.\n"
    assert expanded.problems == ()


@pytest.mark.parametrize(
    ("before", "after", "text"),
    [
        ("Use ", " now.", "Use One two. now."),
        ("| ", " | x |", "| One two. | x |"),
        ("> ", "", "> One\n> two."),
        ("   ", "", "   One\n   two."),
        ("1. ", "", "1. One\n   two."),
        ("  - ", "", "  - One\n    two."),
        ("-\t", "", "-\tOne\n    two."),
    ],
)
def test_an_include_fits_where_it_stands(before: str, after: str, text: str) -> None:
    assert expand(f"{before}{DIRECTIVE}{after}\n", {PART: "One\ntwo.\n"}).text == f"{text}\n"


@pytest.mark.parametrize(
    "source",
    [
        f"```markdown\n{DIRECTIVE}\n```\n",
        f"Text.\n\n    {DIRECTIVE}\n",
        f"A\u2028b\x0cc\x85d.\n\n```\n{DIRECTIVE}\n```\n",
        f"Text.\r\n\r\n```\r\n{DIRECTIVE}\r\n```\r\n",
        f"Write `{DIRECTIVE}` there.\n",
        f"Write ``a ` {DIRECTIVE}`` there.\n",
        f"A \\` mark, then `{DIRECTIVE}` there.\n",
        f"\\``{DIRECTIVE}`\n",
        f"\\```{DIRECTIVE}``\n",
        f"Write `a \\` b `{DIRECTIVE}` there.\n",
        f"| a | b |\n|---|---|\n| ` | a \\| `{DIRECTIVE}` |\n",
        f"A\rb\rc\rd\re.\n\n~~~\n{DIRECTIVE}\n~~~\n",
    ],
)
def test_a_directive_in_code_stays(source: str) -> None:
    assert expand(source, {PART: "One.\n"}) == ExpandedSource(text=source)


@pytest.mark.parametrize(
    "around",
    [
        "A ` here.\n\n{}\n\nA ` there.\n",
        "- A ` here.\n- {}\n- A ` there.\n",
        "# A ` here\n{}\n# A ` there\n",
        "| a | b |\n|---|---|\n| ` | x |\n| {} | x |\n| ` | x |\n",
        "| a | b | c |\n|---|---|---|\n| ` | {} | ` |\n",
        "| ` | {} | ` |\n|---|---|---|\n",
        "A \\`` here, {} and `` there.\n",
        "A \\` here, {} and \\` there.\n",
    ],
)
def test_backticks_that_make_no_code_hide_no_directive(around: str) -> None:
    expanded = expand(around.format(DIRECTIVE), {PART: "One.\n"})

    assert expanded.text == around.format("One.")


@pytest.mark.parametrize(
    "part",
    [
        "---\nA rule above, and one below.\n\n---\n\nEnd.",
        "---\nNote: this: that\n---\nEnd.",
        '---\na: !!int ""\n---\nEnd.',
    ],
)
def test_rules_around_prose_are_not_front_matter(part: str) -> None:
    assert expand(f"{DIRECTIVE}\n", {PART: f"{part}\n"}).text == f"{part}\n"


@pytest.mark.parametrize(
    ("written", "moved"),
    [
        ("[a](<my file.md#x>)", "[a](<../includes/my file.md#x>)"),
        ("[a]( b.md )", "[a]( ../includes/b.md )"),
        ('[r]: b.md "T"', '[r]: ../includes/b.md "T"'),
        ("[r]: <my file.md>", "[r]: <../includes/my file.md>"),
        ("> [r]: b.md", "> [r]: ../includes/b.md"),
        ("[^1]: Some text.", "[^1]: Some text."),
        ("[^1]: Text", "[^1]: Text"),
        ("[Optional]: The name.", "[Optional]: The name."),
    ],
)
def test_only_the_links_of_an_included_text_change(written: str, moved: str) -> None:
    assert expand(f"{DIRECTIVE}\n", {PART: f"{written}\n"}).text == f"{moved}\n"


def test_nested_includes_are_expanded_and_links_still_point_at_their_files() -> None:
    files = {
        PART: "[!INCLUDE [deep](deep/more.md)]\n\nSee [keys](../storage/keys.md#rotate).\n",
        "articles/includes/deep/more.md": (
            "![Portal](media/portal.png) [site](https://example.com/a) [top](#top) [r]\n\n"
            "`[x](code.md)`\n\n[r]: ../ref.md\n"
        ),
    }

    assert expand(f"{DIRECTIVE}\n", files).text == (
        "![Portal](../includes/deep/media/portal.png) [site](https://example.com/a) [top](#top) "
        "[r]\n\n`[x](code.md)`\n\n[r]: ../includes/ref.md\n\nSee [keys](keys.md#rotate).\n"
    )


@pytest.mark.parametrize(
    ("target", "files", "reason"),
    [
        ("../includes/part.md", {}, f"include {PART}: not among the imported files"),
        ("../../../part.md", {}, "include ../../../part.md: not a path inside the repository"),
        ("https://example.com/a.md", {}, "not a path inside the repository"),
        ("keys.md", {}, "include keys.md: it includes itself"),
        (
            "../includes/part.md",
            {PART: "[!INCLUDE [p](part.md)]"},
            f"include part.md (in {PART}): it includes",
        ),
    ],
)
def test_an_include_that_cannot_be_read_stays_and_is_a_problem(
    target: str, files: Mapping[str, str], reason: str
) -> None:
    expanded = expand(f"[!INCLUDE [x]({target})]\n", files)

    assert "[!INCLUDE [" in expanded.text
    (problem,) = expanded.problems
    assert problem.startswith("DocFX: ")
    assert reason in problem


def test_a_nested_directive_that_cannot_be_read_stays_as_written() -> None:
    part = '[!INCLUDE [x](deep/gone.md "T")]\n\n[y](deep/y.md)'

    expanded = expand(f"{DIRECTIVE}\n", {PART: f"{part}\n"})

    assert expanded.text == ('[!INCLUDE [x](deep/gone.md "T")]\n\n[y](../includes/deep/y.md)\n')
    assert expanded.problems == (
        f"DocFX: include articles/includes/deep/gone.md (in {PART}): not among the imported files",
    )


@pytest.mark.parametrize(("before", "lead"), [("> ", "> "), ("- ", "  "), ("> 1. ", ">    ")])
def test_an_indented_include_keeps_its_hard_breaks(before: str, lead: str) -> None:
    expanded = expand(f"{before}{DIRECTIVE}\n", {PART: "One\nTwo  \nThree\n\nFour\n"})

    assert expanded.text == (
        f"{before}One\n{lead}Two  \n{lead}Three\n{lead.rstrip()}\n{lead}Four\n"
    )


@pytest.mark.parametrize("end", ["", "\n", "\n\n", "\n  \n\t\n"])
def test_a_hard_break_at_the_end_of_an_included_file_stays(end: str) -> None:
    expanded = expand(f"{DIRECTIVE}\nNext.\n", {PART: f"One.  {end}"})

    assert expanded.text == "One.  \nNext.\n"


def test_includes_nest_only_so_deep() -> None:
    files = {f"articles/storage/{n}.md": f"[!INCLUDE [n]({n + 1}.md)]" for n in range(20)}

    (problem,) = expand("[!INCLUDE [n](0.md)]", files).problems

    assert f"more than {MAX_INCLUDE_DEPTH} levels deep" in problem


@pytest.mark.parametrize(
    "text", ["`" * 200_000, "` `` " * 60_000, "[!INCLUDE [" * 30_000, "](" * 90_000]
)
def test_odd_text_takes_no_long_time(text: str) -> None:
    started = time.perf_counter()

    expand(f"{DIRECTIVE}\n\n{text}", {PART: text})

    assert time.perf_counter() - started < 10


@pytest.mark.parametrize("before", [">" * 20_000, "Text.\n" + " " * 20_000])
def test_a_long_indent_does_not_multiply_an_included_text(before: str) -> None:
    source = f"{before}{DIRECTIVE}"

    expanded = expand(source, {PART: "x\n" * 20_000})

    assert expanded.text == source
    assert "indented includes past" in expanded.problems[0]


def test_a_long_path_does_not_multiply_the_links_of_an_included_text() -> None:
    folder = "/".join(["d" * 100] * 20)
    text = "[a](b) " * 20_000

    expanded = expand(f"[!INCLUDE [x](~/{folder}/part.md)]", {f"{folder}/part.md": text})

    assert len(expanded.text) < 3 * 2**20
    assert "links of included files past" in expanded.problems[0]


def test_files_that_cannot_be_read_are_not_tried_without_end() -> None:
    files = Files({})
    source = "".join(f"[!INCLUDE [x]({n % 500}.md)]\n" for n in range(2_000))

    expanded = DocfxIncludes().expand(PAGE, source, files)

    assert expanded is not None
    assert expanded.text == source
    assert files.asked == MAX_INCLUDES


def test_a_problem_names_the_path_as_written() -> None:
    (problem,) = expand("[!INCLUDE [x](a%00%1b.md)]").problems

    assert "include a%00%1b.md: not a path inside the repository" in problem
