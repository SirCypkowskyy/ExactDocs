"""deploy/upgrade_check.py still installs a previous release after PyPI yanks it (#533)."""

import runpy
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).parents[4]


@pytest.fixture
def upgrade_check() -> SimpleNamespace:
    path = list(sys.path)
    try:
        return SimpleNamespace(**runpy.run_path(str(ROOT / "deploy" / "upgrade_check.py")))
    finally:
        sys.path[:] = path


def test_the_previous_release_and_its_kernel_are_both_pinned_exactly(
    upgrade_check: SimpleNamespace,
) -> None:
    # uv takes a yanked version only for an exact pin given to it, not for the kernel pin in
    # exactdocs' own metadata: both must be on the command line.
    old, _ = upgrade_check.commands(None, "0.2.0")

    assert old[0] == "uvx"
    assert old[old.index("--from") + 1] == "exactdocs==0.2.0"
    assert old[old.index("--with") + 1] == "exactdocs-kernel==0.2.0"


def test_searches_are_compared_only_while_the_index_format_stays(
    upgrade_check: SimpleNamespace,
) -> None:
    answers = {"libraries": [1], "search v1 token": {"results": [1]}}

    assert upgrade_check.comparable(answers, searches=True) == answers
    assert upgrade_check.comparable(answers, searches=False) == {"libraries": [1]}


@pytest.mark.parametrize(
    ("field", "old", "new", "same"),
    [
        ("candidates", 6, 9, True),
        ("candidates", 6, 6, True),
        ("candidates", 6, 5, False),
        ("candidates", 6, None, False),
        ("reranked", 0, 1, False),
        ("complete", False, True, False),
    ],
)
def test_only_the_candidates_of_a_search_may_differ_and_only_grow(
    upgrade_check: SimpleNamespace, field: str, old: object, new: object, *, same: bool
) -> None:
    changed = upgrade_check.answers_differ(
        {"search v1.4.0 token": {"coverage": {field: old}}},
        {"search v1.4.0 token": {"coverage": {field: new}}},
    )

    lines = [] if same else [f".search v1.4.0 token.coverage.{field}: {old!r} -> {new!r}"]
    assert changed == lines


def test_the_candidates_may_not_change_during_a_reindex(upgrade_check: SimpleNamespace) -> None:
    # check_reindex compares two answers of the same build, outside ``served``.
    before, after = ({"coverage": {"candidates": n}} for n in (6, 9))

    assert upgrade_check.differences(before, after) == [".coverage.candidates: 6 -> 9"]
