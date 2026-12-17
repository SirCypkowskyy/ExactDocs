"""The records ``RetrievalModule.build`` takes stay few, small and filled in one place each.

Builder-origins follows a class only inside the builder's own module, so the ports a record's
fields name count for no builder (#980). Until the metric sees them, these tests hold the line
docs/decisions/retrieval-sub-builders.md draws: the build takes the pinned records and nothing
else but the clock and the tracer, each record has at most ``MAX_OUT`` fields and nests no group
of its own, and one production function fills each record as a group. ``Agents`` is at 15: the
next agent setting needs a record of its own on the build's signature, not a sixteenth field and
not a nested group.
"""

import ast
import dataclasses
import inspect
import types
import typing
from collections import defaultdict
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


@dataclasses.dataclass(frozen=True, slots=True)
class Names:
    """What the names of one module mean for the filler rule."""

    records: dict[str, str]
    """Local name of a record class (an import alias included) to the record's name."""
    replaces: frozenset[str]
    """Local names of ``dataclasses.replace``."""
    modules: frozenset[str]
    """Local names of the ``dataclasses`` module."""


def names(tree: ast.Module) -> Names:
    """Resolve the imports of a module that name a record or ``dataclasses.replace``."""
    found: dict[str, str] = {name: name for name in RECORDS}
    replaces: set[str] = set()
    modules: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            for alias in node.names:
                if alias.name in RECORDS:
                    found[alias.asname or alias.name] = alias.name
                elif node.module == "dataclasses" and alias.name == "replace":
                    replaces.add(alias.asname or alias.name)
        elif isinstance(node, ast.Import):
            modules |= {a.asname or a.name for a in node.names if a.name == "dataclasses"}
    return Names(found, frozenset(replaces), frozenset(modules))


def record_named(node: ast.expr, known: Names) -> str | None:
    """Say which record a name or attribute refers to, if any."""
    if isinstance(node, ast.Name):
        return known.records.get(node.id)
    if isinstance(node, ast.Attribute) and node.attr in RECORDS:
        return node.attr
    return None


def typed(function: ast.FunctionDef | ast.AsyncFunctionDef, known: Names) -> dict[str, str]:
    """Map the parameters and annotated locals of a function to the record they are typed as."""
    found: dict[str, str] = {}
    pairs = [(a.arg, a.annotation) for a in ast.walk(function.args) if isinstance(a, ast.arg)]
    pairs += [
        (n.target.id, n.annotation)
        for n in ast.walk(function)
        if isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name)
    ]
    for name, annotation in pairs:
        nodes = [n for n in ast.walk(annotation) if isinstance(n, ast.expr)] if annotation else []
        named = {record for n in nodes if (record := record_named(n, known))}
        if len(named) == 1:
            found[name] = named.pop()
    return found


def filling(call: ast.Call, known: Names, variables: dict[str, str]) -> str | None:
    """Say which record a call fills: a record called with arguments, or a changed copy of one.

    shortcut: a copy counts only when ``dataclasses.replace``'s first argument is a record call or
    a name annotated with a record. Not seen, until #980 measures record fields directly: a copy
    of an attribute (``self.spending``) or of an unannotated variable, ``copy.replace``,
    ``__replace__``, a record class aliased by assignment (``s = Spending``), and a string
    annotation (``s: "Spending"``).
    """
    record = record_named(call.func, known)
    if record is not None:
        return record if call.args or call.keywords else None
    func = call.func
    copies = (isinstance(func, ast.Name) and func.id in known.replaces) or (
        isinstance(func, ast.Attribute)
        and func.attr == "replace"
        and isinstance(func.value, ast.Name)
        and func.value.id in known.modules
    )
    if not copies or not call.args or not call.keywords:
        return None
    first = call.args[0]
    if isinstance(first, ast.Name):
        return variables.get(first.id)
    return record_named(first.func, known) if isinstance(first, ast.Call) else None


def filled(
    node: ast.AST,
    scope: str,
    known: Names,
    variables: dict[str, str],
    found: dict[str, set[str]],
) -> None:
    """Note, below a node, each call that fills a record; ``Agents()`` alone is a default.

    Args:
        node: The node to search.
        scope: ``<module>:<qualified name>`` of the function or class around the node.
        known: What the module's imports name.
        variables: The names typed as a record in the functions around the node.
        found: Where each record is filled, by record name; updated in place.
    """
    for child in ast.iter_child_nodes(node):
        inner, inner_variables = scope, variables
        if isinstance(child, ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef):
            inner = f"{scope}.{child.name}" if not scope.endswith(":") else f"{scope}{child.name}"
            if not isinstance(child, ast.ClassDef):
                inner_variables = {**variables, **typed(child, known)}
        elif isinstance(child, ast.Call):
            record = filling(child, known, variables)
            if record is not None:
                found[record].add(scope)
        filled(child, inner, known, inner_variables, found)


def fillers(packages: Path = PACKAGES) -> dict[str, set[str]]:
    """Find, for each record, the production functions that fill it."""
    found: dict[str, set[str]] = defaultdict(set)
    for file in sorted(packages.glob("*/src/**/*.py")):
        tree = ast.parse(file.read_text(encoding="utf-8"))
        filled(tree, f"{file.relative_to(packages).as_posix()}:", names(tree), {}, found)
    return dict(found)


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
        f"{over} are not dataclasses or hold more than {MAX_OUT} fields. The ports in a record's"
        f" fields count for no builder, so a record is capped like a builder's inputs: split it"
        f" by what the fields hold ({ADR})"
    )


def test_one_production_function_fills_each_record() -> None:
    found = fillers()
    wrong = {
        name: sorted(found.get(name, ()))
        for name in taken_records()
        if len(found.get(name, ())) != 1
    }
    assert not wrong, (
        f"each record needs exactly one production function that fills it as a group, found"
        f" {wrong}. A record filled in several places is a bag of ports, not a group a caller"
        f" supplies ({ADR})"
    )


def test_the_rules_read_the_records_they_check(tmp_path: Path) -> None:
    (tmp_path / "_more").mkdir()
    (tmp_path / "_more/__init__.py").write_text(
        "from dataclasses import dataclass\n"
        "@dataclass(frozen=True)\nclass R:\n    a: int\n    b: int = 0\n    c = 1\n"
        "class Plain:\n    d: int\n",
        encoding="utf-8",
    )
    assert records(tmp_path) == {"R": 2}
    src = tmp_path / "pkg/src/m.py"
    src.parent.mkdir(parents=True)
    src.write_text(
        "import dataclasses as dc\n"
        "from dataclasses import replace\n"
        "from exactdocs.retrieval import Spending as S, CatalogReads\n"
        "class B:\n    def build(cls):\n        return Agents(x=1), Spending()\n"
        "def fill():\n    return Agents(y=2)\n"
        "def alias():\n    return S(spend=None)\n"
        "def copy(spending: S | None, other):\n"
        "    return replace(spending, spend=1), replace(other, x=1), replace(spending)\n"
        "def module_copy():\n    c: CatalogReads = make()\n    return dc.replace(c, libraries=1)\n"
        "def call_copy():\n    return replace(IndexStores(), chunks=1)\n",
        encoding="utf-8",
    )
    m = "pkg/src/m.py"
    assert fillers(tmp_path) == {
        "Agents": {f"{m}:B.build", f"{m}:fill"},
        "Spending": {f"{m}:alias", f"{m}:copy"},
        "CatalogReads": {f"{m}:module_copy"},
        "IndexStores": {f"{m}:call_copy"},
    }
