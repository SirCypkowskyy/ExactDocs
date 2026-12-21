"""Small import graphs that distinguish syntactic checks from resolved source rules."""

from pathlib import Path, PurePosixPath

import pytest

from archcheck import parse
from archcheck.constants import FIXTURES
from archcheck.report import analyze
from archcheck.rules import Rule


def scan(files: dict[str, str]):
    return analyze(
        [
            parse(PurePosixPath("packages/exactdocs/src") / path, body)
            for path, body in files.items()
        ]
    )


def rules(body: str, path: str = "exactdocs/catalog/service.py") -> set[str]:
    return {item.rule for item in scan({path: body}).diagnostics}


@pytest.mark.parametrize(("lines", "ending"), [(300, ""), (300, "\n"), (301, ""), (301, "\r\n")])
def test_every_physical_line_counts(lines: int, ending: str) -> None:
    source = "\r\n".join(["# comment\u2028continues here"] * lines) + ending
    assert ("module-size" in rules(source)) == (lines > 300)


def test_declaration_modules_need_real_declarations() -> None:
    assert not rules(
        "from typing import Protocol as P\nclass A(P): ...\nclass B(P): ...",
        "exactdocs/catalog/ports/driven.py",
    )
    assert not rules("class A(Exception): ...\nclass B(A): ...", "exactdocs/catalog/errors.py")
    assert not rules(
        (
            "from enum import Enum\n"
            "from typing import TypedDict\n"
            "class A(Enum):\n"
            "    ON = 1\n"
            "class B(TypedDict):\n"
            "    value: str"
        ),
        "exactdocs/catalog/models.py",
    )
    assert not rules(
        "class Price:\n    cents: int\n    def net(self): return self.cents",
        "exactdocs/catalog/models.py",
    )
    assert "wrong-declaration" in rules(
        (
            "from dataclasses import dataclass\n"
            "@dataclass\n"
            "class Run:\n"
            "    port: Port\n"
            "    async def __call__(self): ..."
        ),
        "exactdocs/catalog/dtos.py",
    )
    assert "wrong-declaration" in rules("class Port: ...", "exactdocs/catalog/ports.py")
    assert {"extra-class", "class-helper", "nested-class"} <= rules(
        "class X: ...\nif debug:\n    class Y: ...\ndef helper():\n    class Z: ..."
    )


DTO = "from pydantic import BaseModel\nclass Dto(BaseModel): ..."
SERVICE = "class Service:\n    store: object\n    def save(self): ..."
"""Not a declaration: a field and a method that ignores it."""


@pytest.mark.parametrize(
    ("files", "importing", "base", "accepted"),
    [
        ({"dtos/_base.py": DTO}, "from exactdocs.catalog.dtos._base import Dto", "Dto", True),
        (
            {"dtos/_base.py": DTO},
            "from exactdocs.catalog.dtos._base import Dto as Base",
            "Base",
            True,
        ),
        ({"dtos/_base.py": DTO}, "from exactdocs.catalog.dtos import _base", "_base.Dto", True),
        # Not checked in a sibling: another layer, a re-import, the stdlib, a function.
        ({"models/_base.py": DTO}, "from exactdocs.catalog.models._base import Dto", "Dto", False),
        (
            {"models.py": DTO, "dtos/_base.py": "from exactdocs.catalog.models import Dto"},
            "from exactdocs.catalog.dtos._base import Dto",
            "Dto",
            False,
        ),
        (
            {"dtos/_base.py": "from threading import Thread"},
            "from exactdocs.catalog.dtos._base import Thread",
            "Thread",
            False,
        ),
        (
            {"dtos/_base.py": "def make(): ..."},
            "from exactdocs.catalog.dtos._base import make",
            "make",
            False,
        ),
        # A sibling class its own check rejects, and a foreign class with an accepted name.
        (
            {"dtos/_base.py": SERVICE},
            "from exactdocs.catalog.dtos._base import Service",
            "Service",
            False,
        ),
        (
            {"dtos/_base.py": DTO, "use_cases.py": SERVICE.replace("Service", "Dto")},
            (
                "from exactdocs.catalog.dtos._base import Dto\n"
                "from exactdocs.catalog.use_cases import Dto as Impl"
            ),
            "Impl",
            False,
        ),
    ],
)
def test_a_split_layer_accepts_only_declarations_from_its_sibling_modules(
    files, importing, base, accepted
) -> None:
    child = f"{importing}\nclass Query({base}):\n    store: object\n    def save(self): ..."
    found = scan(
        {
            **{f"exactdocs/catalog/{p}": b for p, b in files.items()},
            "exactdocs/catalog/dtos/_query.py": child,
        }
    )
    flagged = {(item.rule, item.symbol) for item in found.diagnostics}
    assert (("wrong-declaration", "Query") not in flagged) == accepted


@pytest.mark.parametrize(
    ("base", "accepted"), [("dtos/_base.py", True), ("models/_base.py", False)]
)
def test_a_sub_package_of_a_split_layer_builds_on_the_layer_s_bases(base, accepted) -> None:
    module = base.removesuffix(".py").replace("/", ".")
    importing = f"from exactdocs.catalog.{module} import Dto"
    child = f"{importing}\nclass Query(Dto):\n    store: object\n    def save(self): ..."
    found = scan(
        {f"exactdocs/catalog/{base}": DTO, "exactdocs/catalog/dtos/_jobs/_lists.py": child}
    )
    flagged = {(item.rule, item.symbol) for item in found.diagnostics}
    assert (("wrong-declaration", "Query") not in flagged) == accepted


@pytest.mark.parametrize(("base", "accepted"), [(DTO, True), (SERVICE, False)])
def test_a_split_settings_package_builds_on_its_sibling_sections(base, accepted) -> None:
    importing = "from exactdocs.bootstrap.settings._fields import Dto"
    child = f"{importing}\nclass Checked(Dto):\n    def check(self): ..."
    found = scan(
        {
            "exactdocs/bootstrap/settings/_fields.py": base.replace("Service", "Dto"),
            "exactdocs/bootstrap/settings/_auth/_checked.py": child,
        }
    )
    flagged = {(item.rule, item.symbol) for item in found.diagnostics}
    assert (("wrong-declaration", "Checked") not in flagged) == accepted


@pytest.mark.parametrize(
    ("base", "accepted"), [("class Boom(Exception): ...", True), (SERVICE, False)]
)
def test_a_split_errors_package_judges_sibling_bases_the_same_way(base, accepted) -> None:
    name = base.split("(")[0].split(":")[0].removeprefix("class ")
    child = f"from exactdocs.catalog.errors._base import {name}\nclass Other({name}): ..."
    found = scan(
        {"exactdocs/catalog/errors/_base.py": base, "exactdocs/catalog/errors/_x.py": child}
    )
    flagged = {(item.rule, item.symbol) for item in found.diagnostics}
    assert (("wrong-declaration", "Other") not in flagged) == accepted


def test_constants_include_fixed_tables_and_respect_shadowed_constructors() -> None:
    body = """from typing import Final as F, NewType
from types import MappingProxyType as freeze
from re import compile as regex
from sqlalchemy import Table
from pathlib import Path
KEY = object()
value: F[int] = compute()
for item in items:
    names = ('a', 'b')
match mode:
    case 'x': setting = freeze({'a': 1})
pattern = regex('a')
limit = -1 + 3
path = Path('docs')
widget = Table('accounts')
table = {'a': widget.c.name}
cache = {}
kind = NewType('Kind', str)
"""
    found = scan({"exactdocs/catalog/adapters/driven/views.py": body}).diagnostics
    assert {v.symbol for v in found if v.rule == "misplaced-constant"} == {
        "KEY",
        "value",
        "names",
        "setting",
        "pattern",
        "limit",
        "path",
    }
    assert "misplaced-constant" not in rules("def frozenset(x): return x\nstate = frozenset([1])")
    assert not rules("VALUE = 3", "exactdocs/catalog/constants/_limits.py")


@pytest.mark.parametrize(
    ("fixture", "expected"),
    [
        ("good_kinds.py", set()),
        (
            "bad_kinds.py",
            {
                ("wrong-declaration", "Shape"),
                ("wrong-declaration", "Level"),
                ("wrong-declaration", "Box"),
                ("wrong-declaration", "smallest"),
                ("misplaced-constant", "SMALL_SIZES"),
                ("misplaced-constant", "LIMIT"),
            },
        ),
    ],
)
def test_kinds_hold_only_str_enums_and_final_sets_of_them(
    fixture: str, expected: set[tuple[str, str]]
) -> None:
    body = (FIXTURES / fixture).read_text(encoding="utf-8")
    found = scan({"exactdocs/catalog/kinds.py": body}).diagnostics
    assert {(v.rule, v.symbol) for v in found} == expected


def test_import_chains_distinguish_direct_and_resolved_owners() -> None:
    files = {
        "exactdocs/catalog/models/__init__.py": (
            "from ._thing import Thing as Public\n__all__=['Public']"
        ),
        "exactdocs/catalog/models/_thing.py": "class Thing:\n    name: str",
        "exactdocs/catalog/use_cases.py": (
            "from .models import Public as Value\n"
            "def call():\n"
            "    from .adapters.driven.sql import Sql as Value\n"
            "    return Value()"
        ),
        "exactdocs/catalog/adapters/driven/sql.py": "class Sql: ...",
    }
    result = scan(files)
    row = result.modules["exactdocs.catalog.use_cases"]
    assert row.direct == ["exactdocs.catalog.adapters.driven.sql", "exactdocs.catalog.models"]
    assert row.resolved == [
        "exactdocs.catalog.adapters.driven.sql",
        "exactdocs.catalog.models._thing",
    ]
    assert {v.rule for v in result.diagnostics} == {"outward-import"}


@pytest.mark.parametrize(
    "body",
    [
        "from ._leaf import Public",
        "from .public import _name",
        "from . import public as p\np._hidden()",
        "import archcheck._leaf as leaf\nleaf._hidden()",
    ],
)
def test_private_modules_stay_local_and_private_symbols_stay_in_their_file(body: str) -> None:
    files = {
        "archcheck/_leaf.py": "class Public: ...",
        "archcheck/public.py": "",
        "archcheck/test.py": body,
    }
    found = scan(files).diagnostics
    if body == "from ._leaf import Public":
        assert not found
    else:
        assert any(v.rule == "private-symbol" for v in found)


def test_imports_across_private_and_domain_boundaries() -> None:
    files = {
        "exactdocs/catalog/models.py": (
            "from exactdocs.identity._auth.models import Secret\nfrom fastapi import Request"
        ),
        "exactdocs/identity/_auth/models.py": "class Secret: ...",
        "exactdocs/catalog/adapters/driving/_shared.py": "from .mcp import Tool",
        "exactdocs/catalog/adapters/driving/mcp.py": "class Tool: ...",
        "exactdocs/catalog/adapters/driving/http.py": "from ._shared import Tool",
        "exactdocs/catalog/__init__.py": "from .models import Price\n__all__ = ['Other']",
    }
    assert {
        "private-module",
        "domain-import",
        "external-core",
        "adapter-peer",
        "export-mismatch",
    } <= {v.rule for v in scan(files).diagnostics}


@pytest.mark.parametrize(
    "path", ["exactdocs/catalog/module.py", "exactdocs/bootstrap/container/_read.py"]
)
def test_flat_and_packaged_builders_count_every_input(path: str) -> None:
    args = ",".join(f"a{i}" for i in range(13))
    assert "builder-inputs" in rules(
        (
            "class App:\n"
            "    @classmethod\n"
            f"    def _build_read(cls, x, /, {args}, *extra, **options): ..."
        ),
        path,
    )


ENTRY_POINTS = {
    ("builders/_builders.py", "builders"),
    ("closed_sets/_documented_enums.py", "documented_enums"),
    ("closed_sets/_text_aliases.py", "text_aliases"),
    ("closed_sets/_text_tuples.py", "text_tuples"),
    ("dependencies/_bridges.py", "bridges"),
    ("dependencies/_exposure.py", "exposure"),
    ("dependencies/_graph.py", "edges"),
    ("shape/_package_layout.py", "package_layout"),
    ("shape/_shape.py", "inspect_shape"),
    ("source/_syntax.py", "attribute_docstrings"),
    ("source/_syntax.py", "docstring_text"),
}


def test_new_checker_meets_its_own_rules() -> None:
    """``single-importer`` reports only the pinned entry points, each called by ``report``.

    Every subpackage hands its rule to that orchestrator through its ``__init__``. Moving the
    rules next to it would undo the subpackages, so these stay; any other function with one
    importer is still reported (#932).
    """
    here = Path(__file__).parent
    files = {
        str(f.relative_to(here)): f.read_text(encoding="utf-8")
        for f in (here / "archcheck").rglob("*.py")
    }
    assert files
    found = scan(files).diagnostics
    assert [d for d in found if d.rule != Rule.SINGLE_IMPORTER] == []
    single = {
        (d.path.removeprefix("packages/exactdocs/src/archcheck/"), d.symbol)
        for d in found
        if d.rule == Rule.SINGLE_IMPORTER
    }
    assert single == ENTRY_POINTS


def test_bridge_aliases_resolve_under_the_consumer() -> None:
    part = "bridges/_retrieval/_catalog.py"
    source = (
        "import exactdocs.retrieval.models as wanted\n"
        "from exactdocs.catalog.ports.driving import Get as Offered\n"
        "class CatalogReader:\n    'Implements retrieval.ports.driven.Reader'\n"
        "    thing: wanted.Thing\n    offer: Offered\n"
    )
    result = scan({f"exactdocs/bootstrap/{part}": source})
    assert result.bridges == {"CatalogReader": [["retrieval", "catalog"]]}
    assert "bridge-location" in rules(
        source.replace("retrieval.models", "retrieval.ports.driven"), "exactdocs/bootstrap/other.py"
    )
    assert "bridge-direction" in rules(
        source.replace("retrieval", "usage"), f"exactdocs/bootstrap/{part}"
    )


def test_empty_package_and_hidden_names_are_not_a_public_interface() -> None:
    assert not rules("", "exactdocs/catalog/__init__.py")
    assert "invalid-export" in rules(
        "from ._thing import _value\n__all__=['_value']", "exactdocs/catalog/__init__.py"
    )


def test_fan_counts_unique_destinations_and_callers_behind_facades() -> None:
    result = scan(
        {
            "pkg/__init__.py": "from .impl import x, y\n__all__=['x', 'y']",
            "pkg/impl.py": "def x(): ...\ndef y(): ...",
            **{f"client{i}.py": "from pkg import x, y" for i in range(11)},
        }
    )
    assert result.modules["pkg"].direct_in == 11
    assert result.modules["pkg.impl"].resolved_in == 12
    assert result.modules["client0"].resolved_out == 1
    assert {(s.symbol, s.value) for s in result.signals} == {
        ("direct", 11),
        ("resolved", 12),
    }


def test_alias_cycles_terminate_and_keep_the_direct_dependency() -> None:
    result = scan({"a.py": "from b import x", "b.py": "from a import x"})
    assert result.modules["a"].direct == ["b"]


def test_a_driven_port_cannot_reach_the_transport_contract() -> None:
    assert "outward-import" in rules(
        "from ..dtos import Query", "exactdocs/catalog/ports/driven.py"
    )
    assert "outward-import" in rules(
        "from .driving import List", "exactdocs/catalog/ports/driven.py"
    )


def test_debt_preserves_repeated_occurrences_on_one_line() -> None:
    result = scan({"pkg/a.py": "LIMIT = 1; LIMIT = 2"})
    assert [r.symbol for r in result.diagnostics] == ["LIMIT", "LIMIT"]


def test_a_partial_export_list_cannot_hide_a_computed_entry() -> None:
    assert "invalid-export" in rules(
        "from .x import Thing\n__all__=['Thing', *others]", "pkg/__init__.py"
    )
