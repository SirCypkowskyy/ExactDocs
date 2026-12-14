"""What the markup converters share: repository paths, include refusals, the one-line problem."""

import pytest

from exactdocs.ingestion.adapters.driven._markup import (
    include_refusal,
    markup_problem,
    repository_path,
)
from exactdocs.ingestion.constants import MAX_INCLUDE_DEPTH, MAX_MARKUP_REASON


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
    assert repository_path(base, target) == expected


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
def test_include_refusal_says_why_before_reading(
    path: str | None, chain: list[str], expected: str | None
) -> None:
    assert include_refusal(path, chain) == expected


def test_markup_problem_is_one_line_with_the_markup_named() -> None:
    assert markup_problem("AsciiDoc", ["include a.adoc: too large", "x"]) == (
        "AsciiDoc: include a.adoc: too large; x",
    )
    assert markup_problem("AsciiDoc", []) == ()


def test_markup_problem_is_cut_to_the_reason_limit() -> None:
    (problem,) = markup_problem("reStructuredText", ["y" * MAX_MARKUP_REASON])
    assert len(problem) == MAX_MARKUP_REASON
    assert problem.startswith("reStructuredText: y")
    assert problem.endswith("…")
