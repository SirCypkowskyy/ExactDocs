"""Regression cases for the report used to measure source debt."""

from pathlib import PurePosixPath

import pytest

from archcheck import check, parse
from archcheck.report import analyze


def findings(body: str, path="catalog/models.py", **others: str):
    files = {path: body, **others}
    return analyze(
        [parse(PurePosixPath("exactdocs") / name, source) for name, source in files.items()]
    ).diagnostics


def test_private_domain_implementation_and_exported_names() -> None:
    others = {
        "catalog/constants/_data.py": "",
        "catalog/models/_user.py": "class User:\n    name: str",
        "catalog/models/__init__.py": "from ._user import User\n__all__=['User']",
    }
    assert not findings(
        "from .constants._data import _N\nfrom .models._user import User",
        "catalog/use_cases.py",
        **others,
    )
    assert not findings("from exactdocs.catalog.models import User", "bootstrap/use.py", **others)
    found = findings(
        "from exactdocs.catalog.models._user import User", "bootstrap/use.py", **others
    )
    assert "private-module" in {r.rule for r in found}


def test_debt_identifies_each_imported_binding() -> None:
    hits = findings(
        "from .oauth2 import A,B,C",
        "identity/adapters/driven/github.py",
        **{"identity/adapters/driven/oauth2.py": ""},
    )
    assert {r.symbol for r in hits} == {
        f"exactdocs.identity.adapters.driven.oauth2.{n}" for n in "ABC"
    }


def test_only_real_constants_count() -> None:
    code = """from typing import ParamSpec, TypeVarTuple
P = ParamSpec("P")
TS = TypeVarTuple("TS")
JSON = dict[str, int]
_RECORDS: dict = {}
__version__ = '2'
class A:
    LIMIT = 7
    value: int = 1
"""
    assert [r.symbol for r in findings(code)] == ["A.LIMIT"]
    assert not findings("revision='a'\n_CHECK='x'", "bootstrap/migrations/versions/one.py")
    assert not findings('"""Truly empty."""', "catalog/__init__.py")


def test_report_and_conventions_walk_the_same_bindings() -> None:
    code = "match value:\n    case 1: LIMIT = 1\nfor x in values:\n    TABLE = (1,2)"
    violations = check([parse(PurePosixPath("one.py"), code)])
    assert [v.line for v in violations if v.rule == "constant-outside-constants"] == [2, 4]
    assert [v.symbol for v in findings(code)] == ["LIMIT", "TABLE"]


def test_capability_ports_cannot_escape_the_dto_rule() -> None:
    assert "outward-import" in {
        v.rule for v in findings("from ..dtos import Query", "catalog/ports/_search.py")
    }


@pytest.mark.parametrize(
    "filename", ["bootstrap/_read.py", "bootstrap/builders/auth.py", "identity/module/_create.py"]
)
def test_split_builders_stay_in_scope(filename: str) -> None:
    arguments = ",".join(f"x{i}" for i in range(16))
    assert "builder-inputs" in {
        v.rule for v in findings(f"def build_read({arguments}): ...", filename)
    }


def test_one_framework_policy() -> None:
    assert not findings(
        "import yaml, markdown_it\nfrom pydantic import SecretStr", "identity/use_cases.py"
    )
    assert "external-core" in {v.rule for v in findings("from sqlalchemy import Table")}


def test_declaration_rules() -> None:
    code = (
        "class Value:\n    __slots__=('a',)\n    def __init__(self,a): self.a=a\n"
        "def price(): return 10"
    )
    assert not findings(code)
    assert [r.rule for r in findings(code.replace("price", "_price"))] == ["class-helper"]
    assert [r.rule for r in findings(code, "catalog/dtos.py")] == ["class-helper"]
    assert [r.rule for r in findings("def convert(): ...", "catalog/dtos.py")] == ["class-helper"]
    assert not findings(
        "from enum import StrEnum\nclass Reason(StrEnum):\n    A='a'\nclass Bad(UserWarning): ...",
        "catalog/errors.py",
    )
    for method in ["run", "__call__"]:
        assert "wrong-declaration" in {
            r.rule
            for r in findings(f"class Search:\n    repo: object\n    def {method}(self): ...")
        }


def test_builder_measures_delegation_and_ports_facades_can_reexport_both_sides() -> None:
    arguments = ",".join(f"x{i}" for i in range(16))
    assert "builder-inputs" in {
        v.rule
        for v in findings(
            f"def wire({arguments}): return Service.build(x0)", "bootstrap/assembly.py"
        )
    }
    assert not findings("from .driving import List\n__all__=['List']", "catalog/ports/__init__.py")


def test_unregistered_bridge_fields_need_no_magic_docstring() -> None:
    body = (
        "from exactdocs.retrieval.models import Request\n"
        "from exactdocs.catalog.dtos import Response\n"
        "class Reader:\n    ask: Request\n    answer: Response"
    )
    assert "bridge-location" in {v.rule for v in findings(body, "bootstrap/wiring.py")}


def test_public_names_do_not_require_a_package_facade() -> None:
    others = {
        "catalog/models/user.py": "class User:\n    name: str",
        "catalog/models/__init__.py": "from .user import User\n__all__=['User']",
    }
    body = "from exactdocs.catalog.models.user import User"
    assert not findings(body, "bootstrap/start.py", **others)
    assert [r.rule for r in findings(body, "identity/use_cases.py", **others)] == ["domain-import"]
    assert not findings("from exactdocs.catalog.models import User", "bootstrap/start.py", **others)
    others["catalog/models/__init__.py"] = "from .user import User\n__all__=[]"
    found = findings("from exactdocs.catalog.models import User", "bootstrap/start.py", **others)
    assert [r.rule for r in found] == ["export-mismatch"]


@pytest.mark.parametrize(
    ("target", "rule"),
    [
        ("models import _user as User", "private-symbol"),
        ("models import __hidden__ as User", "private-symbol"),
        ("_models.user import User", "private-module"),
        ("constants._x import LIMIT", "private-module"),
    ],
)
def test_bootstrap_cannot_import_underscore_names(target: str, rule: str) -> None:
    found = findings(
        f"from exactdocs.catalog.{target}",
        "bootstrap/start.py",
        **{"catalog/models.py": "", "catalog/_models/user.py": "", "catalog/constants/_x.py": ""},
    )
    assert [r.rule for r in found] == [rule]


def test_dynamic_imports_have_distinct_debt_keys() -> None:
    hits = findings(
        "def first(): return import_module(SDK)\n"
        "def second(): return import_module(SDK)\n"
        "def third(): return import_module(OTHER)",
        "bootstrap/sdk.py",
    )
    assert {v.symbol for v in hits} == {
        "first.import_module(SDK)",
        "second.import_module(SDK)",
        "third.import_module(OTHER)",
    }


def test_renamed_factory_returning_a_service_still_counts() -> None:
    arguments = ",".join(f"x{i}" for i in range(16))
    assert "builder-inputs" in {
        v.rule
        for v in findings(
            f"def wire({arguments}): return Service({arguments})", "bootstrap/assembly.py"
        )
    }


def test_bootstrap_can_read_public_package_version_metadata() -> None:
    assert not findings(
        "from exactdocs import __version__",
        "bootstrap/cli.py",
        **{"__init__.py": "from ._version import __version__\n__all__=['__version__']"},
    )
