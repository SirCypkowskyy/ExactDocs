"""Retrieval's models package: see docs/architecture/domains.md.

``retrieval/models/_index/`` holds what the full-text and vector indexes store, are asked and
answer (#874). ``retrieval/models/_providers/`` holds the provider profiles and model roles
(#875). Neither reaches anything else in ``models``. ``retrieval/models/_search/`` holds the
rest, cut into topic modules (#876). Every other module, tests and evals included, reads the
models through ``retrieval.models`` alone, so moving a model between the three changes no
caller.
"""

from pathlib import Path, PurePosixPath

from archcheck import Index, Module, parse, read_sources
from archcheck.constants import PACKAGES
from archcheck.dependencies import edges

MODELS = "exactdocs.retrieval.models"
INDEX = f"{MODELS}._index"
PROVIDERS = f"{MODELS}._providers"
CLOSED = (INDEX, PROVIDERS)
ROOT = "packages/exactdocs/src/exactdocs/retrieval/models"
FIXTURE = {
    f"{ROOT}/__init__.py": f"from {MODELS}._unsplit import Budgets\n__all__ = ['Budgets']\n",
    f"{ROOT}/_unsplit.py": "class Budgets: ...\n",
    f"{ROOT}/_index/__init__.py": "",
    f"{ROOT}/_index/_chunks.py": "class ChunkId: ...\n",
    f"{ROOT}/_providers/__init__.py": "",
    f"{ROOT}/_providers/_roles.py": "class ModelRole: ...\n",
}


def below(name: str, package: str) -> bool:
    """Tell whether a dotted name is the package or inside it."""
    return f"{name}.".startswith(f"{package}.")


def leaks(modules: list[Module]) -> dict[str, list[str]]:
    """Name what a closed module reaches outside its package and what others import privately."""
    index = Index(modules)
    found = {}
    for module in modules:
        direct, resolved, _ = edges(module, index)
        if home := next((c for c in CLOSED if below(module.name, c)), None):
            wrong = {t for t in direct | resolved if below(t, MODELS) and not below(t, home)}
        elif below(module.name, MODELS):
            continue
        else:
            wrong = {t for t in direct if below(t, MODELS) and t != MODELS}
        if wrong:
            found[module.name] = sorted(wrong)
    return found


def with_module(path: str, source: str) -> dict[str, list[str]]:
    """Run ``leaks`` on the fixture package plus one module."""
    files = {**FIXTURE, path: source}
    return leaks([parse(PurePosixPath(p), s) for p, s in files.items()])


def test_the_index_models_reach_nothing_else_and_callers_use_the_interface() -> None:
    root = PACKAGES / "exactdocs"
    others = [
        parse(PurePosixPath(f.relative_to(PACKAGES.parent).as_posix()), f.read_text("utf-8"))
        for part in ("tests", "evals", "features")
        for f in sorted(Path(root / part).rglob("*.py"))
    ]
    sources = read_sources()
    for closed in CLOSED:
        assert any(below(m.name, closed) and m.name != closed for m in sources)
    assert leaks(sources + others) == {}


def test_a_closed_module_may_not_reach_the_rest_of_the_models() -> None:
    for folder, sibling in (
        ("_index", f"{INDEX}._chunks import ChunkId"),
        ("_providers", f"{PROVIDERS}._roles import ModelRole"),
    ):
        leaf = f"{ROOT}/{folder}/_deep/_leaf.py"
        for source in (
            f"from {MODELS} import Budgets",
            "from exactdocs.retrieval import models\nmodels.Budgets",
            f"import importlib\nimportlib.import_module('{MODELS}')",
            f"from {MODELS} import _unsplit",
        ):
            assert with_module(leaf, source), source
        assert not with_module(leaf, f"from {sibling}")
    assert with_module(f"{ROOT}/_providers/_x.py", f"from {INDEX}._chunks import ChunkId")
    assert with_module(f"{ROOT}/_index/_x.py", f"from {PROVIDERS}._roles import ModelRole")


def test_other_modules_import_the_models_through_their_interface() -> None:
    dtos = "packages/exactdocs/src/exactdocs/retrieval/dtos.py"
    for path in (dtos, "packages/exactdocs/tests/t.py"):
        assert with_module(path, f"from {MODELS}._unsplit import Budgets")
        assert with_module(path, f"from {MODELS} import _index")
        assert with_module(path, f"from {MODELS}._providers import ModelRole")
        assert not with_module(path, f"from {MODELS} import Budgets")
