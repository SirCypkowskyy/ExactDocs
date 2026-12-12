"""Python conventions that ruff cannot check, enforced with an AST walk over ``packages/*/src``.

See docs/architecture/conventions.md. Each rule has a "bad code" fixture in
``fixtures/conventions/`` that the checker must report and a "good code" one it must accept.

Rules (the name is printed in every failure, next to ``file:line``):

``constant-outside-constants``
    A module-level constant (an ``UPPER_CASE`` name, or anything annotated ``Final``) is defined
    outside a ``constants.py`` module or a ``constants/`` package.
``constant-not-final``
    A constant is not annotated ``Final[<type>]``.
``constant-without-docstring``
    A constant is not followed by an attribute docstring.
``function-without-docstring``
    A function, method or nested function, public or private, has no docstring.
``docstring-missing-args``
    The docstring does not list every parameter (``self``/``cls`` excluded) under ``Args:``.
``docstring-missing-returns``
    The function returns a value, but its docstring has no ``Returns:`` (``Yields:`` for a
    generator) section. Properties describe the attribute instead and are exempt.
``field-without-docstring``
    A dataclass or pydantic model field is not followed by an attribute docstring.
``model-without-attribute-docstrings``
    A pydantic model does not set ``use_attribute_docstrings=True`` (itself or through a base).
``dataclass-flags``
    A ``@dataclass`` lacks ``frozen=True``, ``slots=True`` or ``kw_only=True`` and its decorator
    carries no ``# conventions: allow-mutable-dataclass|allow-dict|allow-positional -- <reason>``.
``exception-marker-without-reason``
    An exception marker has no reason after ``--``.
"""

import re
from pathlib import Path, PurePosixPath

import pytest

from archcheck import check, parse, read_sources

PACKAGES = Path(__file__).resolve().parents[3]
FIXTURES = Path(__file__).parent / "fixtures" / "conventions"
# Generated or vendored code that is not written by hand.
EXCLUDED_PARTS = {"_web", "migrations"}


def test_the_code_base_follows_the_conventions() -> None:
    modules = read_sources(PACKAGES, exclude=EXCLUDED_PARTS)
    assert len(modules) > 50, "the checker found too few sources"
    assert {module.path.parts[1] for module in modules} >= {"exactdocs", "exactdocs-kernel"}
    violations = check(modules)
    assert not violations, (
        f"{len(violations)} convention violation(s) (docs/architecture/conventions.md):\n"
        + "\n".join(map(str, violations))
    )


# ---------------------------------------------------------------- each rule, on fixtures


def _check_fixture(name: str, *, as_path: str | None = None) -> list[str]:
    """Check one fixture file, optionally as if it lived at another path.

    Args:
        name: File name in ``fixtures/conventions/``.
        as_path: Path to check it as (e.g. ``pkg/constants.py``); the file name by default.

    Returns:
        ``rule@line`` for every violation.
    """
    source = (FIXTURES / name).read_text()
    module = parse(PurePosixPath(as_path or name), source)
    return [f"{v.rule}@{v.line}" for v in check([module])]


def _lines_marked(name: str, rule: str) -> list[str]:
    """Lines a fixture marks as expected violations with ``# expect: <rule>``.

    Args:
        name: File name in ``fixtures/conventions/``.
        rule: The rule name.

    Returns:
        ``rule@line`` for every line carrying the marker. A marker on a docstring-less ``def``
        line points at the definition itself.
    """
    lines = (FIXTURES / name).read_text().splitlines()
    return [
        f"{rule}@{number}"
        for number, line in enumerate(lines, start=1)
        if re.search(rf"#.*\bexpect: [\w, -]*\b{re.escape(rule)}\b", line)
    ]


BAD = [
    ("constant_outside_constants.py", None, "constant-outside-constants"),
    ("constant_not_final.py", "pkg/constants.py", "constant-not-final"),
    ("constant_without_docstring.py", "pkg/constants/_limits.py", "constant-without-docstring"),
    ("function_without_docstring.py", None, "function-without-docstring"),
    ("docstring_missing_args.py", None, "docstring-missing-args"),
    ("docstring_missing_returns.py", None, "docstring-missing-returns"),
    ("field_without_docstring.py", None, "field-without-docstring"),
    ("model_without_attribute_docstrings.py", None, "model-without-attribute-docstrings"),
    ("dataclass_flags.py", None, "dataclass-flags"),
    ("marker_without_reason.py", None, "exception-marker-without-reason"),
]


@pytest.mark.parametrize(("name", "as_path", "rule"), BAD, ids=[rule for *_, rule in BAD])
def test_bad_code_is_reported(name: str, as_path: str | None, rule: str) -> None:
    expected = _lines_marked(name, rule)
    assert expected, f"{name} marks no line with `# expect: {rule}`"
    reported = {v for v in _check_fixture(name, as_path=as_path) if v.startswith(f"{rule}@")}
    assert sorted(reported) == sorted(expected)  # one per line, however many names it assigns


@pytest.mark.parametrize(
    ("name", "as_path"),
    [("good_module.py", None), ("good_constants.py", "pkg/constants/_limits.py")],
)
def test_good_code_passes(name: str, as_path: str | None) -> None:
    assert _check_fixture(name, as_path=as_path) == []


def test_a_violation_names_file_line_and_rule() -> None:
    module = parse(PurePosixPath("pkg/settings.py"), 'LIMIT: Final[int] = 3\n"""Limit."""\n')
    expected = (
        "pkg/settings.py:1: constant-outside-constants: "
        "move `LIMIT` to the package's `constants.py` (or `constants/`)"
    )
    assert [str(v) for v in check([module])] == [expected]


def test_conventions_follow_model_bases_across_packages(tmp_path: Path) -> None:
    packages = tmp_path / "packages"
    for path, source in {
        "one/src/common/dtos.py": (
            "from pydantic import BaseModel, ConfigDict\n"
            "class Query(BaseModel):\n"
            "    model_config = ConfigDict(use_attribute_docstrings=True)\n"
        ),
        "one/src/common/__init__.py": "from common.dtos import Query\n",
        "two/src/app/search.py": (
            "from common import Query as Base\nclass Search(Base):\n    text: str\n"
        ),
        "two/src/app/migrations/old.py": "not valid Python",
        "two/src/app/_web/vendor.py": "not valid Python",
        "two/tests/test_search.py": "not valid Python",
    }.items():
        target = packages / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(source)

    modules = read_sources(packages, exclude=EXCLUDED_PARTS)
    expected = (
        "packages/two/src/app/search.py:3: field-without-docstring: "
        '`Search.text`: add a """docstring""" on the line after it'
    )
    assert [str(v) for v in check(modules)] == [expected]


def test_fixture_diagnostics_match_the_original_checker() -> None:
    """Pin all messages, including additional rules and repeated hits on the same line."""
    actual = []
    for name, as_path, _ in BAD:
        module = parse(PurePosixPath(as_path or name), (FIXTURES / name).read_text())
        actual.extend(str(v) for v in check([module]))
    assert actual == (FIXTURES / "diagnostics.txt").read_text().splitlines()
