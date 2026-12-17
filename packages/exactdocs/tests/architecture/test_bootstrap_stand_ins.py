"""Bootstrap's builders take retrieval's AI stand-ins as one record, and production fills none.

``Container.build`` and ``ReadSide.build`` used to name five of retrieval's driven ports as
parameters for tests and the eval suite. Builder-origins counts annotations, so splitting
``retrieval/ports/driven.py`` (#881) would have pushed both over 15 origins. They now take
``RetrievalStandIns`` (docs/decisions/retrieval-sub-builders.md, "Bootstrap's stand-ins"). These
tests read both signatures: the parameters are pinned, the only retrieval port either still names
is ``ReadSide.build``'s production ``searchers``, and the record stays a small group of stand-ins
that only tests and the eval suite fill.
"""

import ast
import dataclasses
import inspect
import types
import typing

from archcheck.constants import MAX_OUT, PACKAGES
from exactdocs.bootstrap._wire.read_side import ReadSide
from exactdocs.bootstrap.ai.stand_ins import RetrievalStandIns
from exactdocs.bootstrap.container import Container

ADR = "docs/decisions/retrieval-sub-builders.md"
BUILDERS = {
    "Container.build": (
        Container.build,
        (
            "settings",
            "remote",
            "gateway",
            "renames",
            "tree",
            "files",
            "chunker",
            "retrieval",
            "vector_extension",
            "clock",
            "sign_in",
            "index_backends",
            "resolve_host",
        ),
    ),
    "ReadSide.build": (
        ReadSide.build,
        (
            "engine",
            "settings",
            "access",
            "searchers",
            "retrieval",
            "vector_extension",
            "read_only",
            "spend_engine",
            "clock",
            "index_backends",
        ),
    ),
}
"""Each builder and its pinned parameters, in order."""
PORTS = {"Container.build": frozenset(), "ReadSide.build": frozenset({"Searchers"})}
"""The retrieval ports each builder may still name: production wiring, not stand-ins."""
FIELDS = ("model_roles", "pipelines", "model_factory", "embedding_models", "agent_reads")
"""The stand-ins, in order."""


def classes(hint: object) -> set[type]:
    """Collect the classes inside a type, looking through ``| None`` and generic arguments."""
    found = {hint} if isinstance(hint, type) and hint is not type(None) else set()
    origin = typing.get_origin(hint)
    if isinstance(origin, type) and origin not in {typing.Union, types.UnionType}:
        found.add(origin)
    for argument in typing.get_args(hint):
        found |= classes(argument)
    return found


def hints(builder: object) -> dict[str, object]:
    """Read a builder's parameter types from its real signature."""
    found = typing.get_type_hints(getattr(builder, "__func__", builder))
    found.pop("return", None)
    return found


def fills(tree: ast.Module) -> list[int]:
    """Find the lines that call ``RetrievalStandIns`` with arguments, under any import alias."""
    names = {"RetrievalStandIns"} | {
        alias.asname
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom)
        for alias in node.names
        if alias.name == "RetrievalStandIns" and alias.asname
    }
    return [
        node.lineno
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and (node.args or node.keywords)
        and (
            (isinstance(node.func, ast.Name) and node.func.id in names)
            or (isinstance(node.func, ast.Attribute) and node.func.attr == "RetrievalStandIns")
        )
    ]


def test_the_builders_take_the_pinned_parameters() -> None:
    for name, (builder, pinned) in BUILDERS.items():
        parameters = tuple(inspect.signature(builder).parameters)
        assert parameters == pinned, (
            f"{name} takes {parameters}, the pinned parameters are {pinned}. A new stand-in for"
            f" retrieval goes in RetrievalStandIns, not on the builder ({ADR})"
        )
        assert classes(hints(builder)["retrieval"]) == {RetrievalStandIns}, (
            f"{name}'s retrieval parameter is not RetrievalStandIns | None ({ADR})"
        )


def test_the_builders_name_no_retrieval_port_but_production_wiring() -> None:
    for name, (builder, _) in BUILDERS.items():
        named = {
            kind.__name__
            for hint in hints(builder).values()
            for kind in classes(hint)
            if kind.__module__.startswith("exactdocs.retrieval.ports.")
        }
        assert named <= PORTS[name], (
            f"{name} names the retrieval ports {sorted(named - PORTS[name])}. Builder-origins"
            f" counts annotations, so each port module is an origin: a stand-in goes in"
            f" RetrievalStandIns ({ADR})"
        )


def test_the_record_holds_the_pinned_stand_ins() -> None:
    fields = dataclasses.fields(RetrievalStandIns)
    names = tuple(f.name for f in fields)
    assert names == FIELDS, f"RetrievalStandIns holds {names}, the pinned fields are {FIELDS}"
    assert len(fields) <= MAX_OUT
    assert all(f.default is None for f in fields), (
        "every stand-in defaults to None, so production's adapter is used unless a test or the"
        f" eval suite hands one in ({ADR})"
    )
    nested = {
        f"{name}: {kind.__module__}.{kind.__qualname__}"
        for name, hint in typing.get_type_hints(RetrievalStandIns).items()
        for kind in classes(hint)
        if dataclasses.is_dataclass(kind)
        and not f"{kind.__module__}.".startswith("exactdocs.retrieval.models.")
    }
    assert not nested, f"{nested}: a stand-in is an adapter, not a nested group ({ADR})"


def test_production_fills_no_stand_in() -> None:
    found = {
        f"{file.relative_to(PACKAGES).as_posix()}:{line}"
        for file in sorted(PACKAGES.glob("*/src/**/*.py"))
        for line in fills(ast.parse(file.read_text(encoding="utf-8")))
    }
    assert not found, (
        f"{sorted(found)} fill RetrievalStandIns in production code. Stand-ins are for tests and"
        f" the eval suite; production wiring is a parameter of its own, like searchers ({ADR})"
    )


def test_the_rules_read_what_they_check() -> None:
    tree = ast.parse(
        "from exactdocs.bootstrap.ai.stand_ins import RetrievalStandIns as R\n"
        "import exactdocs.bootstrap.ai.stand_ins as s\n"
        "a = R(model_roles=1)\nb = s.RetrievalStandIns(pipelines=2)\nc = RetrievalStandIns()\n"
    )
    assert fills(tree) == [3, 4]
    assert classes(typing.Mapping[str, list[int]] | None) == {
        str,
        int,
        list,
        typing.get_origin(typing.Mapping[str, int]),
    }
