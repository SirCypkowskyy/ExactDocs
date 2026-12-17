"""Retrieval's models package: see docs/architecture/domains.md.

``retrieval/models/_index/`` holds what the full-text and vector indexes store, are asked and
answer, and how they drift (#874, #876). ``retrieval/models/_providers/`` holds the provider
profiles, model roles and instance roles (#875, #876). ``retrieval/models/_spend/`` holds the
spend ledger, prices and budgets (#876). ``_access.py`` holds library roles for all actions.
None of the four reaches anything else in ``models``.
``retrieval/models/_search/`` holds how a search runs (#876): it reads other parts through their
interfaces, and its parts import each other in one order (``LAYERS``), a later part through an
earlier one's interface, so the package stays a DAG a reader can follow from the bottom. Every
other module, tests and evals included, reads the models through ``retrieval.models`` alone, so
moving a model between the five changes no caller.
"""

from pathlib import Path, PurePosixPath

from archcheck import Index, Module, parse, read_sources
from archcheck.constants import PACKAGES
from archcheck.dependencies import edges

MODELS = "exactdocs.retrieval.models"
INDEX = f"{MODELS}._index"
PROVIDERS = f"{MODELS}._providers"
SPEND = f"{MODELS}._spend"
SEARCH = f"{MODELS}._search"
ACCESS = f"{MODELS}._access"
CLOSED = (INDEX, PROVIDERS, SPEND, ACCESS)
LAYERS = (
    ("_agent", "_hyde", "_libraries", "_outlines", "_packing", "_rerank", "_versions"),
    ("_cache", "_overrides"),
    ("_modes",),
    ("_answers", "_pipeline"),
)
"""The parts of ``_search``, bottom first: a part imports only parts in earlier layers."""
RANK = {f"{SEARCH}.{part}": rank for rank, parts in enumerate(LAYERS) for part in parts}
ROOT = "packages/exactdocs/src/exactdocs/retrieval/models"
FIXTURE = {
    f"{ROOT}/__init__.py": f"from {SEARCH} import DocTarget\n__all__ = ['DocTarget']\n",
    f"{ROOT}/_search/__init__.py": f"from {SEARCH}._versions import DocTarget\n",
    f"{ROOT}/_search/_versions.py": "class DocTarget: ...\n",
    f"{ROOT}/_search/_cache/__init__.py": "",
    f"{ROOT}/_search/_cache/_entries.py": "class CacheEntry: ...\n",
    f"{ROOT}/_search/_modes/__init__.py": "",
    f"{ROOT}/_search/_modes/_kinds.py": "class RetrievalMode: ...\n",
    f"{ROOT}/_index/__init__.py": "",
    f"{ROOT}/_index/_chunks.py": "class ChunkId: ...\n",
    f"{ROOT}/_providers/__init__.py": "",
    f"{ROOT}/_providers/_roles.py": "class ModelRole: ...\n",
    f"{ROOT}/_spend/__init__.py": "",
    f"{ROOT}/_spend/_ledger.py": "class SpendEntry: ...\n",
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


def disorder(modules: list[Module]) -> dict[str, list[str]]:
    """Name what a ``_search`` module imports against ``LAYERS``, or the module when unplaced.

    A module may import its own part's modules, an earlier part's interface and a closed
    package's interface; nothing else in ``models``.
    """
    index = Index(modules)
    found = {}
    for module in modules:
        if not below(module.name, SEARCH) or module.name == SEARCH:
            continue
        home = next((part for part in RANK if below(module.name, part)), None)
        if home is None:
            found[module.name] = [module.name]
            continue
        direct, _, _ = edges(module, index)
        wrong = [
            target
            for target in direct
            if below(target, MODELS)
            and not (below(target, home) and target != home)
            and not (target in RANK and RANK[target] < RANK[home])
            and target not in CLOSED
        ]
        if wrong:
            found[module.name] = sorted(wrong)
    return found


def with_module(path: str, source: str) -> dict[str, list[str]]:
    """Run ``leaks`` on the fixture package plus one module."""
    files = {**FIXTURE, path: source}
    return leaks([parse(PurePosixPath(p), s) for p, s in files.items()])


def ordered(path: str, source: str) -> dict[str, list[str]]:
    """Run ``disorder`` on the fixture package plus one module."""
    files = {**FIXTURE, path: source}
    return disorder([parse(PurePosixPath(p), s) for p, s in files.items()])


def test_the_index_models_reach_nothing_else_and_callers_use_the_interface() -> None:
    root = PACKAGES / "exactdocs"
    others = [
        parse(PurePosixPath(f.relative_to(PACKAGES.parent).as_posix()), f.read_text("utf-8"))
        for part in ("tests", "evals", "features")
        for f in sorted(Path(root / part).rglob("*.py"))
    ]
    sources = read_sources()
    assert any(m.name == ACCESS for m in sources)
    for closed in set(CLOSED) - {ACCESS}:
        assert any(below(m.name, closed) and m.name != closed for m in sources)
    assert leaks(sources + others) == {}


def test_a_closed_module_may_not_reach_the_rest_of_the_models() -> None:
    assert with_module(f"{ROOT}/_access.py", f"from {INDEX} import ChunkId")
    leaves = [f"{ROOT}/_access.py"]
    for folder, sibling in (
        ("_index", f"{INDEX}._chunks import ChunkId"),
        ("_providers", f"{PROVIDERS}._roles import ModelRole"),
        ("_spend", f"{SPEND}._ledger import SpendEntry"),
    ):
        leaf = f"{ROOT}/{folder}/_deep/_leaf.py"
        assert not with_module(leaf, f"from {sibling}")
        leaves.append(leaf)
    for leaf in leaves:
        for source in (
            f"from {MODELS} import Budgets",
            "from exactdocs.retrieval import models\nmodels.Budgets",
            f"import importlib\nimportlib.import_module('{MODELS}')",
            f"from {MODELS} import _search",
        ):
            assert with_module(leaf, source), source
    assert with_module(f"{ROOT}/_providers/_x.py", f"from {INDEX}._chunks import ChunkId")
    assert with_module(f"{ROOT}/_index/_x.py", f"from {PROVIDERS}._roles import ModelRole")
    assert with_module(f"{ROOT}/_spend/_x.py", f"from {INDEX}._chunks import ChunkId")
    assert with_module(f"{ROOT}/_spend/_x.py", f"from {SEARCH}._versions import DocTarget")


def test_other_modules_import_the_models_through_their_interface() -> None:
    dtos = "packages/exactdocs/src/exactdocs/retrieval/dtos.py"
    for path in (dtos, "packages/exactdocs/tests/t.py"):
        assert with_module(path, f"from {SEARCH}._versions import DocTarget")
        assert with_module(path, f"from {SPEND} import SpendEntry")
        assert with_module(path, f"from {MODELS} import _index")
        assert with_module(path, f"from {MODELS}._providers import ModelRole")
        assert not with_module(path, f"from {MODELS} import DocTarget")


def test_the_search_models_import_each_other_in_one_order() -> None:
    sources = read_sources()
    names = {m.name for m in sources}
    assert set(RANK) <= names
    assert disorder(sources) == {}


def test_a_search_part_imports_only_earlier_parts_through_their_interface() -> None:
    pipeline = f"{ROOT}/_search/_pipeline.py"
    assert not ordered(pipeline, f"from {SEARCH}._modes import RetrievalMode")
    assert ordered(pipeline, f"from {SEARCH}._modes._kinds import RetrievalMode")
    modes = f"{ROOT}/_search/_modes/_x.py"
    assert not ordered(modes, f"from {SEARCH}._cache import CacheEntry")
    assert not ordered(modes, f"from {SEARCH}._versions import DocTarget")
    assert not ordered(modes, f"from {INDEX} import ChunkId")
    for source in (
        f"from {SEARCH}._cache._entries import CacheEntry",
        f"from {SEARCH} import DocTarget",
        f"from {SEARCH}._modes import ModeChoice",
        f"from {MODELS} import DocTarget",
        f"from {INDEX}._chunks import ChunkId",
    ):
        assert ordered(modes, source), source
    assert ordered(f"{ROOT}/_search/_versions.py", f"from {SEARCH}._cache import CacheEntry")
    assert ordered(f"{ROOT}/_search/_unplaced.py", "")
