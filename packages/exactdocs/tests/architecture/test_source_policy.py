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
    assert not findings("def convert(): ...", "catalog/dtos.py")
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
        ("models import __hidden as User", "private-symbol"),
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
        "bootstrap/cli/commands.py",
        **{"__init__.py": "from ._version import __version__\n__all__=['__version__']"},
    )


def test_kernel_and_settings_declarations_follow_their_actual_layer() -> None:
    for path, code in {
        "exactdocs_kernel/errors.py": "class Bad(Exception): ...\nclass Worse(Bad): ...",
        "exactdocs_kernel/listing.py": "class Row:\n    x: int\ndef page(): ...",
        "exactdocs/bootstrap/settings.py": "class A(BaseModel): ...\nclass B(BaseSettings): ...",
    }.items():
        assert not analyze([parse(PurePosixPath(path), code)]).diagnostics
    assert not findings("def _helper(): ...\ndef rule(): ...", "catalog/models/_rules.py")
    assert [
        r.rule for r in findings("class Worker:\n    store: object\n    def save(self): ...")
    ] == ["wrong-declaration"]


def test_registration_exempts_only_command_inputs() -> None:
    args = ",".join(f"a{i}" for i in range(16))
    code = f"""
@app.command
def start({args}): pass
@tool.command(name='read')
def fetch({args}): pass
def stop({args}): pass
app.command(stop)
def wire({args}):
    one = Service()
    return one, a0
"""
    assert [(r.rule, r.symbol) for r in findings(code, "bootstrap/_wire.py")] == [
        ("builder-inputs", "wire"),
        ("builder-tuple", "wire"),
    ]


def test_lazy_registration_exempts_only_the_named_handlers_inputs() -> None:
    args = ",".join(f"a{i}" for i in range(16))
    code = f"def add({args}): return Service(), a0\ndef wire({args}): pass"
    registry = """
app.command("exactdocs.bootstrap.catalog:add", help="Add a library.")
app.command("exactdocs.bootstrap.other:wire")
"""
    assert [
        (r.rule, r.symbol)
        for r in findings(code, "bootstrap/catalog.py", **{"bootstrap/registry.py": registry})
    ] == [("builder-tuple", "add"), ("builder-inputs", "wire")]


def test_final_module_path_exposes_imports_and_respects_shadowing() -> None:
    code = """from exactdocs.catalog.constants import SDK as path
import importlib
def load():
    return importlib.import_module(path)
def dynamic(path):
    return importlib.import_module(path)
"""
    hits = findings(
        code,
        "catalog/adapters/driven/one.py",
        **{
            "catalog/constants.py": (
                "from typing import Final\n"
                'SDK: Final[str] = "exactdocs.catalog.adapters.driven.two"'
            ),
            "catalog/adapters/driven/two.py": "",
        },
    )
    assert [(v.rule, v.line) for v in hits] == [("adapter-peer", 4), ("dynamic-import", 6)]


def test_metadata_and_stdlib_imports_do_not_expand_the_package_api() -> None:
    assert not findings("import os, sys\n__all__=[]", "bootstrap/__init__.py")
    assert not findings(
        "from exactdocs.catalog.models import __version__",
        "bootstrap/use.py",
        **{"catalog/models.py": "__version__ = '2'"},
    )
