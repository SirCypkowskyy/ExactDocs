"""The records ``RetrievalModule.build`` takes stay few and small.

Builder-origins counts the modules of the record fields a builder reads (#980), so a sub-builder
is charged for the ports it reads through a record. These tests keep the layout
docs/decisions/retrieval-sub-builders.md draws: the build takes the pinned records and nothing
else but the clock and the tracer, and each record has at most ``MAX_OUT`` fields and nests no
group of its own. ``Agents`` is at 15: the next agent setting needs a record of its own on the
build's signature, not a sixteenth field and not a nested group. Who fills a record is no longer
pinned: a second filler names the adapters it fills, and every builder that reads them is charged.
"""

import ast
import dataclasses
import inspect
import types
import typing
from pathlib import Path

from archcheck.constants import MAX_OUT, PACKAGES
from exactdocs.retrieval import RetrievalModule

ADR = "docs/decisions/retrieval-sub-builders.md"
INPUTS = PACKAGES / "exactdocs/src/exactdocs/retrieval/module/_inputs"
RECORDS = frozenset(
    {"Agents", "CatalogReads", "IndexStores", "ModelProviders", "SearchPolicy", "Spending"}
)
"""The records the build takes; adding, removing or renaming one is a decision for the ADR."""
PARAMETERS = ("catalog", "stores", "policy", "providers", "spending", "agents", "clock", "tracer")
"""The build's parameters, in order: one per record, then the two most tests pass alone."""
LOOSE = frozenset({"clock", "tracer"})
"""The parameters that are not records."""


def taken() -> dict[str, object]:
    """Read the class of each parameter of ``RetrievalModule.build``, ``| None`` stripped."""
    hints = typing.get_type_hints(RetrievalModule.build.__func__)
    hints.pop("return", None)
    found: dict[str, object] = {}
    for name, hint in hints.items():
        union = isinstance(hint, types.UnionType) or typing.get_origin(hint) is typing.Union
        kinds = [kind for kind in typing.get_args(hint) if kind is not type(None)] if union else []
        found[name] = kinds[0] if len(kinds) == 1 else hint
    return found


def taken_records() -> dict[str, type]:
    """Name the record classes the build takes, wherever they are defined."""
    return {
        kind.__name__: kind
        for name, kind in taken().items()
        if name not in LOOSE and isinstance(kind, type)
    }


def is_dataclass(node: ast.ClassDef) -> bool:
    """Tell whether a class is decorated with ``dataclass``, called or not."""
    for decorator in node.decorator_list:
        target = decorator.func if isinstance(decorator, ast.Call) else decorator
        name = target.attr if isinstance(target, ast.Attribute) else getattr(target, "id", "")
        if name == "dataclass":
            return True
    return False


def records(inputs: Path = INPUTS) -> dict[str, int]:
    """Count the fields of every dataclass defined below ``_inputs/``, subpackages included."""
    found: dict[str, int] = {}
    for file in sorted(inputs.rglob("*.py")):
        for node in ast.walk(ast.parse(file.read_text(encoding="utf-8"))):
            if isinstance(node, ast.ClassDef) and is_dataclass(node):
                found[node.name] = sum(
                    isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name)
                    for item in node.body
                )
    return found


def test_the_build_takes_the_pinned_records_the_clock_and_the_tracer() -> None:
    parameters = tuple(inspect.signature(RetrievalModule.build).parameters)
    kinds = {name: getattr(kind, "__name__", kind) for name, kind in taken().items()}
    assert parameters == PARAMETERS, (
        f"RetrievalModule.build takes {parameters}, the pinned parameters are {PARAMETERS}."
        f" A new input goes in the record it belongs to, or in a new record: see 'Adding a"
        f" sub-builder' in {ADR}, then update RECORDS, PARAMETERS and the ADR"
    )
    assert set(taken_records()) == RECORDS, (
        f"RetrievalModule.build's records are {kinds}, the pinned set is {sorted(RECORDS)} ({ADR})"
    )


def test_inputs_define_the_pinned_records_and_no_others() -> None:
    found = set(records())
    assert found == RECORDS, (
        f"retrieval/module/_inputs/ defines {sorted(found)}, the pinned set is {sorted(RECORDS)}."
        f" A record is one group of adapters a caller supplies together; see 'Adding a"
        f" sub-builder' in {ADR} before adding one, then update RECORDS and the ADR"
    )


def nested(hint: object) -> set[str]:
    """Name the dataclasses inside a field's type that are not ``retrieval.models`` values.

    Args:
        hint: The field's type; ``| None`` and generic arguments are looked through.

    Returns:
        ``<module>.<class>`` of each such dataclass.
    """
    found: set[str] = set()
    value = f"{getattr(hint, '__module__', '')}.".startswith("exactdocs.retrieval.models.")
    if isinstance(hint, type) and dataclasses.is_dataclass(hint) and not value:
        found.add(f"{hint.__module__}.{hint.__qualname__}")
    for argument in typing.get_args(hint):
        found |= nested(argument)
    return found


def test_a_record_nests_no_group_of_its_own() -> None:
    inside = {
        f"{name}.{field}": sorted(groups)
        for name, kind in taken_records().items()
        for field, hint in typing.get_type_hints(kind).items()
        if (groups := nested(hint))
    }
    assert not inside, (
        f"{inside}: a record's field holds a dataclass that is not a value of retrieval.models."
        f" A group of adapters is a new record and goes on RetrievalModule.build's signature,"
        f" where the pin, the cap and the filler rule see it ({ADR})"
    )


def test_each_record_holds_at_most_the_builder_limit() -> None:
    sizes = {
        name: len(dataclasses.fields(kind)) if dataclasses.is_dataclass(kind) else None
        for name, kind in taken_records().items()
    }
    over = {name: size for name, size in sizes.items() if size is None or size > MAX_OUT}
    assert not over, (
        f"{over} are not dataclasses or hold more than {MAX_OUT} fields. A record is one group of"
        f" adapters a caller supplies together, capped like a builder's inputs: split it by what"
        f" the fields hold ({ADR})"
    )


def test_the_rule_counts_the_fields_of_every_dataclass_below_inputs(tmp_path: Path) -> None:
    (tmp_path / "_more").mkdir()
    (tmp_path / "_more/__init__.py").write_text(
        "from dataclasses import dataclass\n"
        "@dataclass(frozen=True)\nclass R:\n    a: int\n    b: int = 0\n    c = 1\n"
        "class Plain:\n    d: int\n",
        encoding="utf-8",
    )
    assert records(tmp_path) == {"R": 2}
