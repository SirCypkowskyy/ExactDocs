"""External index backends (#352) are optional extras behind one adapter module each.

Every entry of ``INDEX_BACKENDS`` names an adapter module in ``retrieval/adapters/driven`` that
defines its factories, and an extra that ``pyproject.toml`` declares; the extra's packages are
imported by that module alone (lazily, by ``bootstrap/indexes/backends.py``), so an install
without the extra, or with it and the backend not configured, never imports them.
"""

import ast
import tomllib
from pathlib import Path, PurePosixPath

import pytest

from archcheck import Index, parse, read_sources
from exactdocs.bootstrap.indexes.constants import INDEX_BACKENDS
from exactdocs.bootstrap.indexes.kinds import IndexBackendKind

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
KINDS = list(INDEX_BACKENDS.values())


def _module_path(module: str) -> Path:
    path = SRC / Path(*module.split("."))
    return path / "__init__.py" if path.is_dir() else path.with_suffix(".py")


def _imported(tree: ast.Module) -> set[str]:
    """The modules a module imports, and each of their parents (``from a.b import c``: a, a.b)."""
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
            modules = [node.module]
        else:
            continue
        for module in modules:
            parts = module.split(".")
            names |= {".".join(parts[: n + 1]) for n in range(len(parts))}
    return names


@pytest.fixture(scope="module")
def workspace() -> Index:
    return Index(read_sources(exclude=frozenset()))


@pytest.fixture(scope="module")
def importers(workspace: Index) -> dict[str, set[Path]]:
    """Include nested SDK imports without reparsing every file for each backend."""
    result: dict[str, set[Path]] = {}
    for module in workspace.files.values():
        path = ROOT.parents[1] / module.path
        if path.is_relative_to(SRC):
            for package in _imported(module.tree):
                result.setdefault(package, set()).add(path)
    return result


def test_the_scanner_finds_importers(importers: dict[str, set[Path]]) -> None:
    assert (
        _module_path("exactdocs.bootstrap.storage.database._engines._open")
        in importers["sqlalchemy"]
    )
    assert _module_path("exactdocs.bootstrap.ai.models_sdk._access") in importers["azure.identity"]


def defines_factory(workspace: Index, module: str, factory: str) -> bool:
    resolved = workspace.resolve(f"{module}.{factory}")
    owner, _, name = resolved.rpartition(".")
    if owner != module and not owner.startswith(module + "."):
        return False
    return owner in workspace.files and any(
        isinstance(node, ast.FunctionDef) and node.name == name
        for node in workspace.files[owner].tree.body
    )


@pytest.mark.parametrize("kind", KINDS, ids=[k.name for k in KINDS])
def test_a_backend_has_an_adapter_module_defining_its_factories(
    kind: IndexBackendKind, workspace: Index
) -> None:
    path = _module_path(kind.module)
    assert path.is_relative_to(SRC / "exactdocs" / "retrieval" / "adapters" / "driven"), path
    for factory in (kind.search, kind.vectors):
        if factory:
            assert defines_factory(workspace, kind.module, factory)


def test_a_packaged_backend_must_reexport_its_factory() -> None:
    module = parse(PurePosixPath("pkg/backend/_factory.py"), "def open_index(): ...")
    for body, expected in [("", False), ("from ._factory import open_index as build", True)]:
        public = parse(PurePosixPath("pkg/backend/__init__.py"), body)
        assert defines_factory(Index([module, public]), "pkg.backend", "build") is expected


@pytest.mark.parametrize("kind", KINDS, ids=[k.name for k in KINDS])
def test_a_backends_extra_is_declared_and_imported_by_its_adapter_alone(
    kind: IndexBackendKind,
    importers: dict[str, set[Path]],
) -> None:
    if kind.extra is None:
        assert not kind.packages, "packages come from an extra"
        return
    project = tomllib.loads((ROOT / "pyproject.toml").read_text("utf-8"))["project"]
    assert kind.extra in project["optional-dependencies"], kind.extra
    for package in kind.packages:
        adapter = _module_path(kind.module)
        for importer in importers.get(package, set()):
            assert importer == adapter or (
                adapter.name == "__init__.py" and importer.is_relative_to(adapter.parent)
            ), (package, importer)
