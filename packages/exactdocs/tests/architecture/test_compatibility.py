"""Small regressions that aggregate retrieval metrics and AST comparisons miss."""

import ast
import importlib
import json
from enum import Enum
from pathlib import Path
from typing import Any

import pytest

from compare_revisions import differences


def answer(word: str) -> dict[str, Any]:
    return {"score": 1.0, "rows": {"v1/client": [{"id": "a", "text": word}, {"id": "b"}]}}


def test_an_identical_function_can_deliver_different_text() -> None:
    before = "WORD = 'old'\ndef render(): return WORD"
    after = before.replace("old", "new")
    assert ast.compare(ast.parse(before).body[1], ast.parse(after).body[1])
    old, new = ast.parse(before).body[0], ast.parse(after).body[0]
    assert isinstance(old, ast.Assign)
    assert isinstance(new, ast.Assign)
    one = answer(ast.literal_eval(old.value))
    two = answer(ast.literal_eval(new.value))
    assert one["score"] == two["score"]
    assert differences(one, two) == ["rows.v1/client[0].text: 'old' -> 'new'"]


@pytest.mark.parametrize("change", ["order", "missing", "extra", "type"])
def test_query_comparison_requires_every_result_in_order(change: str) -> None:
    before = answer("same")
    after = answer("same")
    assert not differences(before, after)
    hits = after["rows"]["v1/client"]
    if change == "order":
        hits.reverse()
    elif change == "missing":
        hits.pop()
    elif change == "extra":
        hits.append({"id": "c"})
    else:
        hits[0]["text"] = None
    assert any("v1/client" in item for item in differences(before, after))


def test_openapi_enum_components_keep_their_public_names() -> None:
    schema = Path(__file__).parents[4] / "web/openapi.json"
    components = json.loads(schema.read_text())["components"]["schemas"]
    for domain, names in {
        "catalog": ("RefKind", "TagMatch", "VersionOrigin"),
        "ingestion": ("RefKind", "VersionOrigin"),
        "retrieval": ("TagMatch",),
    }.items():
        module = importlib.import_module(f"exactdocs.{domain}.models")
        for name in names:
            enum = getattr(module, name)
            assert issubclass(enum, Enum)
            assert enum.__module__ == module.__name__
            assert enum.__qualname__ == name
            assert f"exactdocs__{domain}__models__{name}" in components
