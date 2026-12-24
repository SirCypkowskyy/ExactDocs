"""What the markup converters share: repository paths, include refusals, the one-line problem."""

from collections import UserDict

import pytest

from exactdocs.ingestion.adapters.driven.markdown_chunker._sections import _anchor
from exactdocs.ingestion.adapters.driven.markup._includes import include_path, repository_path
from exactdocs.ingestion.adapters.driven.markup._problems import markup_problem
from exactdocs.ingestion.adapters.driven.markup.markdown_writer import slug
from exactdocs.ingestion.constants import MAX_INCLUDE_DEPTH, MAX_MARKUP_REASON
from exactdocs.ingestion.models import IncludeRefused


def test_paths_are_trimmed_before_choosing_the_root() -> None:
    assert repository_path(" /x ", folder="local", root="docs") == "docs/x"
    assert repository_path(" x ", folder="local") == "local/x"


@pytest.mark.parametrize(
    ("base", "target", "expected"),
    [
        ("doc/guide", "page.rst", "doc/guide/page.rst"),
        ("doc/guide", "./a/../b.rst", "doc/guide/b.rst"),
        ("doc/guide", "../shared/x.rst", "doc/shared/x.rst"),
        ("doc", "/x.rst", "doc/x.rst"),
        ("", "a//b.rst", "a/b.rst"),
        ("doc", "/", "doc"),
        ("", "/", None),
        ("", "", None),
        ("doc", "../../x.rst", None),
        ("", "../x.rst", None),
        ("doc", ".git/config", None),
        ("doc", "a/.GIT/HEAD", None),
        ("doc", "a\\b.rst", None),
        ("doc", "https://example.com/x.rst", None),
        ("doc", "a\x00b.rst", None),
    ],
)
def test_repository_path_stays_inside_the_repository(
    base: str, target: str, expected: str | None
) -> None:
    assert repository_path(target, folder=base, root=base) == expected


@pytest.mark.parametrize(
    ("path", "chain", "expected"),
    [
        (None, ["page.rst"], "not a path inside the repository"),
        ("page.rst", ["page.rst"], "it includes itself"),
        ("a.rst", ["b.rst", "page.rst"], None),
        (
            "x.rst",
            [f"{n}.rst" for n in range(MAX_INCLUDE_DEPTH + 1)],
            f"more than {MAX_INCLUDE_DEPTH} levels deep",
        ),
        ("x.rst", [f"{n}.rst" for n in range(MAX_INCLUDE_DEPTH)], None),
    ],
)
def test_include_path_says_why_before_reading(
    path: str | None, chain: list[str], expected: str | None
) -> None:
    assert include_path(path, chain) == (IncludeRefused(reason=expected) if expected else path)


def test_markup_problem_is_one_line_with_the_markup_named() -> None:
    assert markup_problem(
        "AsciiDoc", ["include a.adoc: too large", "x", "include a.adoc: too large"]
    ) == ("AsciiDoc: include a.adoc: too large; x",)
    assert markup_problem("AsciiDoc", []) == ()


def test_markup_problem_is_cut_to_the_reason_limit() -> None:
    (problem,) = markup_problem("reStructuredText", ["y" * MAX_MARKUP_REASON])
    assert len(problem) == MAX_MARKUP_REASON
    assert problem.startswith("reStructuredText: y")
    assert problem.endswith("…")


@pytest.mark.parametrize("issue", [slug, _anchor])
def test_heading_suffixes_match_first_free_search(issue) -> None:
    used = {}
    old = set()
    for base in ["a", "a", "a-1", "a", "a-4", "a", "a", "a-1", "", ""] * 3:
        expected = base
        n = 0
        while expected in old:
            n += 1
            expected = f"{base}-{n}"
        old.add(expected)
        assert issue(base, used) == expected


@pytest.mark.parametrize("issue", [slug, _anchor])
def test_repeated_headings_take_linear_work(issue) -> None:
    class Counted(UserDict[str, int]):
        probes = 0

        def __contains__(self, key: object) -> bool:
            self.probes += 1
            assert self.probes <= 60_000
            return super().__contains__(key)

    used = Counted()
    for _ in range(20_000):
        last = issue("a", used)
    assert last == "a-19999"
