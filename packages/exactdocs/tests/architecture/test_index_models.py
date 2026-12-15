"""Retrieval's index models need nothing from its other models: see docs/architecture/domains.md.

``retrieval/models/_index/`` holds what the full-text and vector indexes store, are asked and
answer. The index adapters import only those names, so they keep working while the rest of
``models`` is split (#874).
"""

import ast

from archcheck.constants import PACKAGES

INDEX = PACKAGES / "exactdocs/src/exactdocs/retrieval/models/_index"
MODELS = "exactdocs.retrieval.models"


def outside_imports(source: str) -> list[str]:
    """Name every import of ``retrieval.models`` that leaves ``_index``."""
    found = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.ImportFrom):
            found.append("." * node.level + (node.module or ""))
        elif isinstance(node, ast.Import):
            found.extend(alias.name for alias in node.names)
    return [
        name
        for name in found
        if name.startswith("..")  # a relative import that climbs out of _index
        or (f"{name}.".startswith(f"{MODELS}.") and not name.startswith(f"{MODELS}._index"))
    ]


def test_the_index_models_import_nothing_from_the_rest_of_the_models() -> None:
    leaves = sorted(INDEX.glob("*.py"))
    assert len(leaves) > 1
    assert {
        path.name: names
        for path in leaves
        if (names := outside_imports(path.read_text(encoding="utf-8")))
    } == {}


def test_the_check_sees_an_import_of_the_rest_of_the_models() -> None:
    assert outside_imports("from exactdocs.retrieval.models import Budgets") == [MODELS]
    assert outside_imports("import exactdocs.retrieval.models._unsplit") == [f"{MODELS}._unsplit"]
    assert outside_imports("from .. import _unsplit") == [".."]
    assert not outside_imports("from exactdocs.retrieval.models._index._chunks import ChunkId")
    assert not outside_imports("from exactdocs.retrieval.constants import RRF_K")
    assert not outside_imports("from ._chunks import ChunkId")
