"""Small import graphs that distinguish syntactic checks from resolved source rules."""

from pathlib import Path, PurePosixPath

import pytest

from archcheck import parse
from archcheck.report import analyze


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


def test_a_split_layer_accepts_bases_from_its_sibling_modules() -> None:
    base = "from pydantic import BaseModel\nclass Dto(BaseModel): ..."
    # Without an accepted base, a field and a method that ignores it is no declaration.
    child = (
        "from exactdocs.catalog.dtos._base import Dto\n"
        "class Query(Dto):\n"
        "    store: object\n"
        "    def save(self): ..."
    )
    found = scan(
        {"exactdocs/catalog/dtos/_base.py": base, "exactdocs/catalog/dtos/_query.py": child}
    )
    assert "wrong-declaration" not in {item.rule for item in found.diagnostics}
    elsewhere = scan(
        {
            "exactdocs/catalog/models/_base.py": base,
            "exactdocs/catalog/dtos/_query.py": child.replace("dtos._base", "models._base"),
        }
    )
    assert "wrong-declaration" in {item.rule for item in elsewhere.diagnostics}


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


def test_new_checker_meets_its_own_rules() -> None:
    here = Path(__file__).parent
    files = {
        str(f.relative_to(here)): f.read_text(encoding="utf-8")
        for f in (here / "archcheck").rglob("*.py")
    }
    assert files
    assert scan(files).diagnostics == []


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
