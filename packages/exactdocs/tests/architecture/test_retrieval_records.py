"""The records ``RetrievalModule.build`` takes stay few, small and filled in one place each.

Builder-origins follows a class only inside the builder's own module, so the ports a record's
fields name count for no builder (#980). Until the metric sees them, these tests hold the line
docs/decisions/retrieval-sub-builders.md draws: a pinned set of records, at most ``MAX_OUT``
fields each, and one production function that fills each record as a group. ``Agents`` is at 15:
the next agent setting needs a record of its own, not a sixteenth field.
"""

import ast
from collections import defaultdict
from pathlib import Path

from archcheck.constants import MAX_OUT, PACKAGES

ADR = "docs/decisions/retrieval-sub-builders.md"
INPUTS = PACKAGES / "exactdocs/src/exactdocs/retrieval/module/_inputs"
RECORDS = frozenset(
    {"Agents", "CatalogReads", "IndexStores", "ModelProviders", "SearchPolicy", "Spending"}
)
"""The records the build takes; adding, removing or renaming one is a decision for the ADR."""


def is_dataclass(node: ast.ClassDef) -> bool:
    """Tell whether a class is decorated with ``dataclass``, called or not."""
    for decorator in node.decorator_list:
        target = decorator.func if isinstance(decorator, ast.Call) else decorator
        name = target.attr if isinstance(target, ast.Attribute) else getattr(target, "id", "")
        if name == "dataclass":
            return True
    return False


def records(inputs: Path = INPUTS) -> dict[str, int]:
    """Count the fields of every dataclass defined below ``_inputs/``, by class name."""
    found: dict[str, int] = {}
    for file in sorted(inputs.glob("*.py")):
        for node in ast.parse(file.read_text(encoding="utf-8")).body:
            if isinstance(node, ast.ClassDef) and is_dataclass(node):
                found[node.name] = sum(
                    isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name)
                    for item in node.body
                )
    return found


def filled(node: ast.AST, scope: str, found: dict[str, set[str]]) -> None:
    """Note, below a node, each call that fills a record; ``Agents()`` alone is a default.

    Args:
        node: The node to search.
        scope: ``<module>:<qualified name>`` of the function or class around the node.
        found: Where each record is filled, by record name; updated in place.
    """
    for child in ast.iter_child_nodes(node):
        inner = scope
        if isinstance(child, ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef):
            inner = f"{scope}.{child.name}" if not scope.endswith(":") else f"{scope}{child.name}"
        elif isinstance(child, ast.Call):
            func = child.func
            name = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", "")
            if name in RECORDS and (child.args or child.keywords):
                found[name].add(scope)
        filled(child, inner, found)


def fillers(packages: Path = PACKAGES) -> dict[str, set[str]]:
    """Find, for each record, the production functions that fill it."""
    found: dict[str, set[str]] = defaultdict(set)
    for file in sorted(packages.glob("*/src/**/*.py")):
        module = file.relative_to(packages).as_posix()
        filled(ast.parse(file.read_text(encoding="utf-8")), f"{module}:", found)
    return dict(found)


def test_the_build_takes_the_pinned_records_and_no_others() -> None:
    found = set(records())
    assert found == RECORDS, (
        f"retrieval/module/_inputs/ defines {sorted(found)}, the pinned set is {sorted(RECORDS)}."
        f" A record is one group of adapters a caller supplies together; see 'Adding a"
        f" sub-builder' in {ADR} before adding one, then update RECORDS and the ADR"
    )


def test_each_record_holds_at_most_the_builder_limit() -> None:
    over = {name: count for name, count in records().items() if count > MAX_OUT}
    assert not over, (
        f"{over} hold more than {MAX_OUT} fields. The ports in a record's fields count for no"
        f" builder, so a record is capped like a builder's inputs: split it by what the fields"
        f" hold ({ADR})"
    )


def test_one_production_function_fills_each_record() -> None:
    found = fillers()
    wrong = {name: sorted(found.get(name, ())) for name in RECORDS if len(found.get(name, ())) != 1}
    assert not wrong, (
        f"each record needs exactly one production function that fills it as a group, found"
        f" {wrong}. A record filled in several places is a bag of ports, not a group a caller"
        f" supplies ({ADR})"
    )


def test_the_rules_read_the_records_they_check(tmp_path: Path) -> None:
    (tmp_path / "_r.py").write_text(
        "from dataclasses import dataclass\n"
        "@dataclass(frozen=True)\nclass R:\n    a: int\n    b: int = 0\n    c = 1\n"
        "class Plain:\n    d: int\n",
        encoding="utf-8",
    )
    assert records(tmp_path) == {"R": 2}
    src = tmp_path / "pkg/src/m.py"
    src.parent.mkdir(parents=True)
    src.write_text(
        "class B:\n    def build(cls):\n        return Agents(x=1), Spending()\n"
        "def fill():\n    return Agents(y=2)\n",
        encoding="utf-8",
    )
    assert fillers(tmp_path) == {"Agents": {"pkg/src/m.py:B.build", "pkg/src/m.py:fill"}}
