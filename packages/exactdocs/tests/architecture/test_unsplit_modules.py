"""Nothing outside a package imports its ``_unsplit`` module directly.

A module that becomes a package moves its code to ``_unsplit.py`` behind an ``__init__`` that
re-exports it, until the code is cut into topic modules (docs/decisions/closed-value-sets.md,
decision 1). Callers that read it through the package need no change at each cut. This holds
for every ``_unsplit.py`` under ``packages/*/src``, tests, evals, behave steps and the
``deploy/`` scripts included.
"""

from pathlib import Path, PurePosixPath

from archcheck import Index, Module, parse, read_sources
from archcheck.constants import PACKAGES
from archcheck.dependencies import edges

PACKAGE = "exactdocs.identity.models"
ROOT = "packages/exactdocs/src/exactdocs/identity/models"
FIXTURE = {
    f"{ROOT}/__init__.py": f"from {PACKAGE}._unsplit import Role\n__all__ = ['Role']\n",
    f"{ROOT}/_unsplit.py": "class Role: ...\n",
}


def below(name: str, package: str) -> bool:
    """Tell whether a dotted name is the package or inside it."""
    return f"{name}.".startswith(f"{package}.")


def unsplit_packages(packages: Path = PACKAGES) -> set[str]:
    """Name the package of each ``_unsplit.py`` below ``packages/*/src``."""
    return {
        ".".join(path.relative_to(src).parent.parts)
        for src in packages.glob("*/src")
        for path in src.rglob("_unsplit.py")
    }


def reach_ins(modules: list[Module], packages: set[str]) -> dict[str, list[str]]:
    """Name each module outside a package that imports that package's ``_unsplit``."""
    index = Index(modules)
    found = {}
    for module in modules:
        direct, _, _ = edges(module, index)
        wrong = {
            target
            for package in packages
            if not below(module.name, package)
            for target in direct
            if below(target, f"{package}._unsplit")
        }
        if wrong:
            found[module.name] = sorted(wrong)
    return found


def with_module(path: str, source: str) -> dict[str, list[str]]:
    """Run ``reach_ins`` on the fixture package plus one module."""
    files = {**FIXTURE, path: source}
    return reach_ins([parse(PurePosixPath(p), s) for p, s in files.items()], {PACKAGE})


def test_no_module_outside_a_package_imports_its_unsplit_module() -> None:
    root = PACKAGES / "exactdocs"
    folders = [root / "tests", root / "evals", root / "features", PACKAGES.parent / "deploy"]
    others = [
        parse(PurePosixPath(f.relative_to(PACKAGES.parent).as_posix()), f.read_text("utf-8"))
        for folder in folders
        for f in sorted(folder.rglob("*.py"))
        if "node_modules" not in f.parts
    ]
    assert reach_ins(read_sources() + others, unsplit_packages()) == {}


def test_every_unsplit_module_below_a_src_folder_is_found(tmp_path: Path) -> None:
    for path in (
        "a/src/a/models/_unsplit.py",
        "b/src/b/x/errors/_unsplit.py",
        "c/tests/_unsplit.py",
    ):
        (tmp_path / path).parent.mkdir(parents=True)
        (tmp_path / path).touch()
    assert unsplit_packages(tmp_path) == {"a.models", "b.x.errors"}


def test_a_module_outside_the_package_may_not_import_its_unsplit_module() -> None:
    for path in (
        "packages/exactdocs/src/exactdocs/identity/use_cases.py",
        "packages/exactdocs/tests/t.py",
        "deploy/smoke_local.py",
    ):
        for source in (
            f"from {PACKAGE}._unsplit import Role",
            f"from {PACKAGE} import _unsplit",
            f"import {PACKAGE}._unsplit",
        ):
            assert with_module(path, source), (path, source)
        assert not with_module(path, f"from {PACKAGE} import Role")


def test_a_module_inside_the_package_may_import_its_unsplit_module() -> None:
    assert not with_module(f"{ROOT}/_topic.py", f"from {PACKAGE}._unsplit import Role")
