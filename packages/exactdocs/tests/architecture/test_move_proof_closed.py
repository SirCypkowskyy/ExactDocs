"""What the proof cannot follow is a discrepancy, never a pass."""

import pytest

from move_cases import SRC, found, kinds, tree
from moveproof import prove

ONE = "def helper():\n    return 1\n"
TWO = "def helper():\n    return 2\n"
USER = "from app.a import helper\n\ndef use():\n    return helper()\n"
ZZ = {"zz/x": ONE, "zz/y": TWO}


def test_a_reader_in_an_untouched_module_is_followed() -> None:
    base = tree(a=ONE, b=TWO, c=USER)
    assert ("use", "helper: app.b.helper -> app.a.helper") in found(
        base, tree(a=TWO, b=ONE, c=USER), "rebound"
    )


def test_a_package_cannot_export_another_definition_under_the_same_name() -> None:
    base = tree({"zz/__init__": "from app.zz.x import helper\n", **ZZ})
    head = tree({"zz/__init__": "from app.zz.y import helper\n", **ZZ})
    assert found(base, head, "rebound") == [("app.zz.helper", "app.zz.x.helper -> app.zz.y.helper")]


@pytest.mark.parametrize(
    ("body", "detail"),
    [
        ("return __file__", f"__file__: {SRC}/models.py -> {SRC}/models/__init__.py"),
        ("return __package__", "__package__: app -> app.models"),
        (
            "from . import helpers\n    return helpers",
            "from . import helpers: app.helpers -> unresolved",
        ),
        (
            "from .helpers import x\n    return x",
            "from .helpers import x: app.helpers.x -> unresolved",
        ),
    ],
    ids=["file", "package", "relative-module", "relative-name"],
)
def test_a_module_turned_into_a_package_changes_what_its_bodies_see(body: str, detail: str) -> None:
    source = f"def where():\n    {body}\n"
    helpers = {"helpers": "x = 1\n"}
    head = tree({"models/__init__": source}, **helpers)
    assert found(tree(models=source, **helpers), head, "rebound") == [("where", detail)]
    plain = "def where():\n    return __name__\n"
    assert prove(tree(models=plain), tree({"models/__init__": plain})).passed


def test_an_import_inside_a_body_is_resolved_where_the_body_lives() -> None:
    source = "def load():\n    from app.zz import helper\n    return helper\n"
    base = tree({"zz/__init__": "from app.zz.x import helper\n", **ZZ}, a=source)
    head = tree({"zz/__init__": "from app.zz.y import helper\n", **ZZ}, a=source)
    assert ("load", "from app.zz import helper: app.zz.x.helper -> app.zz.y.helper") in found(
        base, head, "rebound"
    )


def test_statements_that_stay_together_keep_their_order() -> None:
    start, first, second = "from app.reg import register\n", "register(1)\n", "register(2)\n"
    reg = {"reg": "def register(value):\n    return value\n"}
    verdict = prove(tree(a=start + first + second, **reg), tree(a=start + second + first, **reg))
    assert kinds(verdict) == [("reordered", "<statement>")]
    assert verdict.discrepancies[0].detail == "now runs after <statement> (register(2))"
    late = "import os\n\nos.environ['X'] = '1'\nfrom app.reg import register\n\nregister(1)\n"
    head = late.replace("from app.reg import register\n", "").replace(
        "import os\n", start + "import os\n"
    )
    assert [
        (f.kind, f.detail) for f in prove(tree(a=late, **reg), tree(a=head, **reg)).discrepancies
    ] == [("reordered", "the imports that run after it changed")]


def test_a_global_write_lands_in_the_module_of_the_writer() -> None:
    source = "from app.cfg import LIMIT\n\ndef raise_limit():\n    global LIMIT\n    LIMIT = 5\n"
    cfg = {"cfg": "LIMIT = 3\n"}
    assert found(tree(a=source, **cfg), tree(b=source, **cfg), "rebound") == [
        ("raise_limit", "global LIMIT: app.a.LIMIT -> app.b.LIMIT")
    ]
    assert prove(tree(a=source, **cfg), tree(a=source + "\n", **cfg)).passed


@pytest.mark.parametrize(
    "binder",
    ["type Row = list[int]\n", "for Row in (1, 2):\n    pass\n", "if (Row := 3):\n    pass\n"],
    ids=["type", "loop", "walrus"],
)
def test_a_name_bound_without_an_assignment_is_not_a_builtin(binder: str) -> None:
    reader = "def use():\n    return Row\n"
    assert prove(tree(a=binder + reader), tree(a="import app.b\n", b=binder + reader)).passed
    assert found(tree(a=binder + reader), tree(a=binder, b=reader), "rebound") == [
        ("use", "Row: app.a.Row -> unresolved")
    ]


def test_a_star_import_cannot_be_followed() -> None:
    source = "from app.b import *\n\ndef use():\n    return len(helper())\n"
    assert found(tree(a=source, b=ONE), tree(a=source + "\n", b=ONE), "rebound") == [
        ("use", "helper: unresolved -> unresolved\nlen: unresolved -> unresolved"),
        ("app.a.use", "unresolved -> unresolved"),
    ]


def test_an_import_kept_for_its_effect_cannot_be_dropped() -> None:
    base = "import app.plugins\nfrom app import signals\n\ndef use():\n    return 1\n"
    extra = {"plugins": "x = 1\n", "signals": "y = 1\n"}
    verdict = prove(tree(a=base, **extra), tree(a="def use():\n    return 1\n", **extra))
    assert kinds(verdict) == [
        ("vanished", "import app.plugins"),
        ("vanished", "from app import signals"),
    ]
    kept = "from app.b import use\nimport app.plugins\nfrom app import signals\n"
    assert prove(
        tree(a=base, **extra), tree(a=kept, b="def use():\n    return 1\n", **extra)
    ).passed


def test_a_reader_keeps_the_submodules_its_module_imported() -> None:
    source = "import os.path\n\ndef use():\n    return os.path.sep\n"
    assert found(tree(a=source), tree(a=source.replace("os.path\n", "os\n", 1)), "rebound") == [
        ("use", "import os.path: loaded -> gone")
    ]


def test_a_future_import_changes_every_statement_below_it() -> None:
    source = "def use(x: int) -> int:\n    return x\n"
    head = "from __future__ import annotations\n\n" + source
    assert found(tree(a=source), tree(a=head), "rebound") == [
        ("use", "__future__: nothing -> annotations")
    ]
    assert found(tree(a=head), tree(b=source), "rebound") == [
        ("use", "__future__: annotations -> nothing")
    ]


@pytest.mark.parametrize(
    ("after", "detail"),
    [
        ("__all__ = []\n", "dropped helper"),
        ("__all__ = ['helper', 'other']\n", "added other"),
        ("__all__ = [name for name in ('helper',)]\n", "not a literal list of names"),
        ("__all__ = ['helper']\n__all__ += ['other']\n", "not a literal list of names"),
        ("", "the list is gone"),
    ],
    ids=["emptied", "extended", "computed", "augmented", "removed"],
)
def test_the_export_list_of_a_module_is_part_of_the_proof(after: str, detail: str) -> None:
    base = tree(a=ONE + "__all__ = ['helper']\n")
    assert found(base, tree(a=ONE + after), "exports") == [("app.a.__all__", detail)]
    assert prove(base, tree(a="__all__ = ('helper',)\n" + ONE)).passed


def test_an_attribute_of_a_module_is_followed_like_an_import() -> None:
    user = "import app.a as m\n\ndef use():\n    return m.helper()\n"
    assert found(tree(a=ONE, c=user), tree(b=ONE, a="", c=user), "rebound") == [
        ("use", "m.helper: app.b.helper -> unresolved")
    ]
    assert prove(tree(a=ONE, c=user), tree(b=ONE, a="from app.b import helper\n", c=user)).passed


def test_a_moved_definition_cannot_stay_named_in_a_string() -> None:
    lazy = "PATH = 'app.a:helper'\nMODULE = 'app.a'\n"
    assert found(tree(a=ONE, c=lazy), tree(b=ONE, c=lazy), "rebound") == [
        ("app.a:helper", "still named in a string, which the proof cannot follow"),
        ("app.a", "still named in a string, which the proof cannot follow"),
    ]
    assert prove(tree(a=ONE, c=lazy), tree(b=ONE, a="from app.b import helper\n", c=lazy)).passed


@pytest.mark.parametrize(
    "call", ["globals()", "eval('helper')", "exec('pass')", "vars()", "locals()", "dir()"]
)
def test_a_moved_statement_cannot_reach_into_its_module_namespace(call: str) -> None:
    source = f"def use():\n    return {call}\n"
    name = call.partition("(")[0]
    assert found(tree(a=source), tree(b=source), "rebound") == [
        ("use", f"{name}: the names of app.a -> the names of app.b")
    ]
    assert prove(tree(a=source), tree(a=source + "\n")).passed


@pytest.mark.parametrize("call", ["dir(thing)", "vars(thing)"])
def test_a_builtin_that_is_given_an_object_reads_the_object(call: str) -> None:
    source = f"def use(thing):\n    return {call}\n"
    assert prove(tree(a=source), tree(b=source)).passed
    passed = f"def use(thing, read={call.partition('(')[0]}):\n    return read()\n"
    assert found(tree(a=passed), tree(b=passed), "rebound")


def test_a_new_top_level_package_is_not_a_move() -> None:
    head = {**tree(a=ONE + "\n"), "packages/app/src/json/__init__.py": ""}
    assert kinds(prove(tree(a=ONE), head)) == [("appeared", "json")]


def test_a_relative_import_that_leaves_the_tree_cannot_be_followed() -> None:
    source = "def load():\n    from .. import helper\n    return helper\n"
    top = tree({"__init__": "helper = 1\n"})
    assert found({**top, **tree({"zz/a": source})}, {**top, "top.py": source}, "rebound") == [
        ("load", "from .. import helper: app.helper -> unresolved")
    ]


def test_an_import_kept_for_a_type_checker_is_read() -> None:
    source = (
        "from typing import IO, cast\nfrom app.x import Model\n\n"
        "def use(loaded):\n    source: IO[bytes] | None = None\n"
        "    return cast('Model', loaded), source\n"
    )
    homes = {"x": "class Model: ...\n"}
    head = tree(a="from app.b import use\n", b=source, **homes)
    assert prove(tree(a=source, **homes), head).passed
    unread = source.replace("import IO, cast", "import IO, Any, cast")
    assert found(tree(a=unread, **homes), head, "vanished") == [
        (
            "from typing import Any",
            "nothing in its module read it, so it ran for its effect or its name",
        )
    ]


def test_a_string_may_name_a_new_module_that_took_a_moved_name() -> None:
    cli = "def main():\n    return 1\n\ndef serve():\n    return 2\n"
    base = tree(cli=cli, c="ENTRY = 'none'\n")
    head = tree({"cli/__init__": "", "cli/main": cli}, c="ENTRY = 'app.cli.main:serve'\n")
    assert [name for name, detail in found(base, head, "rebound") if "string" in detail] == []
    stale = tree({"cli/__init__": "", "cli/main": cli}, c="ENTRY = 'app.cli:serve'\n")
    assert [name for name, detail in found(base, stale, "rebound") if "string" in detail] == [
        "app.cli:serve"
    ]
