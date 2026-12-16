"""Python conventions that ruff cannot check, enforced with an AST walk over ``packages/*/src``.

See docs/architecture/conventions.md. Each rule has a "bad code" fixture in
``fixtures/conventions/`` that the checker must report and a "good code" one it must accept.

Rules (the name is printed in every failure, next to ``file:line``):

``constant-outside-constants``
    A module-level constant (an ``UPPER_CASE`` name, or anything annotated ``Final``) is defined
    outside a ``constants.py`` module or a ``constants/`` package. A domain's ``kinds`` module may
    hold ``Final`` sets of its closed value sets too.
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

from pathlib import Path, PurePosixPath

from archcheck import check, parse, read_sources
from archcheck.constants import FIXTURE_PATHS, FIXTURES


def test_the_code_base_follows_the_conventions() -> None:
    """Check all convention sources in both packages."""
    modules = read_sources()
    assert len(modules) > 50, "the checker found too few sources"
    assert {module.path.parts[1] for module in modules} >= {"exactdocs", "exactdocs-kernel"}
    violations = check(modules)
    assert not violations, (
        f"{len(violations)} convention violation(s) (docs/architecture/conventions.md):\n"
        + "\n".join(map(str, violations))
    )


# ---------------------------------------------------------------- each rule, on fixtures


def _check_fixture(file: Path) -> list[str]:
    """Collect all diagnostics from an isolated fixture.

    Args:
        file: Source in the convention fixture directory.

    Returns:
        The complete diagnostic strings for this file.
    """
    path = PurePosixPath(FIXTURE_PATHS[file.name])
    return [str(v) for v in check([parse(path, file.read_text(encoding="utf-8"))])]


def test_fixture_diagnostics_are_pinned() -> None:
    """Compare every hit including duplicate names and unexpected hits on good code."""
    assert {file.name for file in FIXTURES.glob("*.py")} == FIXTURE_PATHS.keys()
    actual = [v for name in FIXTURE_PATHS for v in _check_fixture(FIXTURES / name)]
    expected = (FIXTURES / "diagnostics.txt").read_text().splitlines()
    assert actual == expected


def test_a_violation_names_file_line_and_rule() -> None:
    """Report each diagnostic in the compiler format."""
    module = parse(PurePosixPath("pkg/settings.py"), 'LIMIT: Final[int] = 3\n"""Limit."""\n')
    expected = (
        "pkg/settings.py:1: constant-outside-constants: "
        "move `LIMIT` to the package's `constants.py` (or `constants/`)"
    )
    assert [str(v) for v in check([module])] == [expected]


def test_conventions_follow_model_bases_across_packages(tmp_path: Path) -> None:
    """Follow a re-export across packages and ignore generated or out-of-scope paths.

    Args:
        tmp_path: The temporary workspace.
    """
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
        "exactdocs/src/exactdocs/_web/vendor.py": "not valid Python",
        "two/tests/test_search.py": "not valid Python",
    }.items():
        target = packages / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(source)

    modules = read_sources(packages)
    expected = (
        "packages/two/src/app/search.py:3: field-without-docstring: "
        '`Search.text`: add a """docstring""" on the line after it'
    )
    assert [str(v) for v in check(modules)] == [expected]


def test_the_checker_follows_its_own_rules() -> None:
    """Check the checker and this test module with production conventions."""
    here = Path(__file__).parent
    files = [*sorted((here / "archcheck").rglob("*.py")), Path(__file__)]
    modules = [
        parse(PurePosixPath(file.relative_to(here)), file.read_text(encoding="utf-8"))
        for file in files
    ]
    violations = check(modules)
    assert not violations, "\n".join(map(str, violations))
