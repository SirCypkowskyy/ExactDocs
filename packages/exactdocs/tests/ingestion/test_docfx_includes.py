"""DocFX includes (#1201): what a directive becomes, and what leaves it as it is."""

import time
from collections.abc import Mapping

import pytest

from exactdocs.ingestion.adapters.driven.markup.docfx import DocfxIncludes
from exactdocs.ingestion.constants import MAX_INCLUDE_DEPTH
from exactdocs.ingestion.models import ExpandedSource, IncludeRefused

PAGE = "articles/storage/keys.md"
PART = "articles/includes/part.md"
DIRECTIVE = "[!INCLUDE [part](../includes/part.md)]"


class Files:
    """A fake ``IncludedFiles``: the given files, everything else refused."""

    def __init__(self, files: Mapping[str, str]) -> None:
        self.files = files

    def read(self, path: str) -> str | IncludeRefused:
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
    ],
)
def test_a_directive_in_code_stays(source: str) -> None:
    assert expand(source, {PART: "One.\n"}) == ExpandedSource(text=source)


def test_backticks_of_two_paragraphs_make_no_code() -> None:
    source = f"A ` here.\n\n{DIRECTIVE}\n\nA ` there.\n"

    assert expand(source, {PART: "One.\n"}).text == "A ` here.\n\nOne.\n\nA ` there.\n"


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
        ("../includes/part.md", {PART: "[!INCLUDE [p](part.md)]"}, "include part.md: it includes"),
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
