"""A name leads to its own definition, wherever and however a statement reads it."""

import pytest

from move_cases import found, kinds, tree
from moveproof import prove

ONE = "def helper():\n    return 1\n"
ARGS = (
    "from os.path import split\nfrom typing import Annotated\n\n"
    "Limit = Annotated[int, 'limit']\nLibrary = Annotated[int, 'library']\n"
    "FIRST, SECOND = split('a/b')\n"
)


@pytest.mark.parametrize(("one", "other"), [("Limit", "Library"), ("FIRST", "SECOND")])
def test_two_names_with_one_value_are_two_names(one: str, other: str) -> None:
    user = f"from app.args import {one}, {other}\n\ndef search():\n    return {one}, {other}\n"
    swapped = user.replace(
        f"import {one}, {other}", f"import {one} as {other}\nfrom app.args import {other} as {one}"
    )
    lines = [f"{a}: app.args.{a} -> app.args.{b}" for a, b in ((one, other), (other, one))]
    assert found(tree(args=ARGS, tools=user), tree(args=ARGS, tools=swapped), "rebound")[0] == (
        "search",
        "\n".join(sorted(lines)),
    )
    assert prove(tree(args=ARGS, tools=user), tree(args=ARGS, tools=user + "\n")).passed


def test_a_class_body_reads_its_module_before_it_assigns() -> None:
    source = (
        "from app.x import parse, timeout\n\n"
        "class Reader:\n    parse = staticmethod(parse)\n    timeout = timeout\n"
    )
    homes = {"x": "def parse(): ...\ntimeout = 1\n", "y": "def parse(): ...\ntimeout = 2\n"}
    head = tree(a=source.replace("app.x", "app.y"), **homes)
    assert found(tree(a=source, **homes), head, "rebound")[0] == (
        "Reader",
        "parse: app.x.parse -> app.y.parse\ntimeout: app.x.timeout -> app.y.timeout",
    )
    own = "class Config:\n    timeout = 5\n    retry = timeout * 2\n"
    assert prove(tree(a=own), tree(b=own)).passed


@pytest.mark.parametrize(
    ("body", "read"),
    [
        ("from app import old\n    return old.helper()", "old.helper"),
        ("import app.old as m\n    return m.helper()", "m.helper"),
        ("import app.old\n    return app.old.helper()", "app.old.helper"),
    ],
    ids=["from", "alias", "plain"],
)
def test_an_attribute_of_a_module_imported_in_a_body_is_followed(body: str, read: str) -> None:
    user = f"def use():\n    {body}\n"
    assert found(tree(old=ONE, c=user), tree(old="", new=ONE, c=user), "rebound") == [
        ("use", f"{read}: app.new.helper -> unresolved")
    ]
    kept = tree(old="from app.new import helper\n", new=ONE, c=user)
    assert prove(tree(old=ONE, c=user), kept).passed


def test_a_new_submodule_cannot_take_the_name_of_a_package_attribute() -> None:
    head = tree({"pkg/__init__": "from app.pkg.helper import helper\n", "pkg/helper": ONE})
    assert found(tree({"pkg/__init__": ONE}), head, "rebound") == [
        (
            "app.pkg.helper",
            "app.pkg binds helper to app.pkg.helper.helper, which this module replaces",
        )
    ]
    gone = tree({"pkg/__init__": "", "pkg/helper": ONE})
    assert found(tree({"pkg/__init__": ONE}), gone, "rebound")[0] == (
        "app.pkg.helper",
        "app.pkg bound helper and no longer does, so the name now leads to this module",
    )
    named = tree({"pkg/__init__": "from app.pkg._helper import helper\n", "pkg/_helper": ONE})
    assert prove(tree({"pkg/__init__": ONE}), named).passed


def test_a_quoted_annotation_is_a_read() -> None:
    source = "from app.x import Helper\n\ndef use(v: 'Helper') -> 'list[Helper]':\n    return v\n"
    homes = {"x": "class Helper: ...\n", "y": "class Helper: ...\n"}
    head = tree(a=source.replace("app.x", "app.y"), **homes)
    assert found(tree(a=source, **homes), head, "rebound")[0] == (
        "use",
        "Helper: app.x.Helper -> app.y.Helper",
    )
    word = "from typing import Literal\n\ndef use(mode: Literal['fast']):\n    return mode\n"
    assert prove(tree(a=word), tree(b=word)).passed


def test_an_import_of_a_deleted_name_is_reported_where_it_stands() -> None:
    user = {"c": "from app.pkg import old\n"}
    base = tree({"pkg/__init__": "", "pkg/old": ONE}, **user)
    head = tree({"pkg/__init__": "", "pkg/new": ONE}, **user)
    assert found(base, head, "rebound") == [("app.c.old", "app.pkg.old -> unresolved")]
    fresh = {**base, **tree(d="from app.pkg import gone\n")}
    assert found(base, fresh, "rebound") == [("app.d.gone", "unbound -> unresolved")]


def test_a_package_keeps_its_init_file_while_it_has_modules() -> None:
    package, bare = tree({"pkg/__init__": "", "pkg/x": ONE}), tree({"pkg/x": ONE + "\n"})
    assert kinds(prove(package, bare)) == [("vanished", "app.pkg")]
    assert kinds(prove(bare, tree({"pkg/__init__": "", "pkg/x": ONE}))) == [("appeared", "app.pkg")]
    assert prove(
        tree(pkg=ONE), tree({"pkg/__init__": "from app.pkg.x import helper\n", "pkg/x": ONE})
    ).passed


def test_the_encoding_and_the_docstring_belong_to_the_module() -> None:
    cookie = "# -*- coding: latin-1 -*-\n"
    assert found(tree(a=ONE), tree(a=cookie + ONE), "rebound") == [
        ("app.a coding", "none -> latin-1")
    ]
    about = '"""About."""\n'
    assert kinds(prove(tree(a=about + ONE), tree(a=ONE))) == [("vanished", "app.a.__doc__")]
    assert prove(tree(a=about + ONE), tree(a='"""Else."""\n' + ONE)).passed


def test_a_name_imported_for_the_type_checker_is_not_there_at_run_time() -> None:
    limit = {"limits": "class Limit:\n    value = 3\n"}
    clamp = "def clamp(value):\n    return Limit()\n"
    guarded = "from typing import TYPE_CHECKING\n\nif TYPE_CHECKING:\n"
    guarded += "    from app.limits import Limit\n\n"
    base = tree(old="from app.limits import Limit\n\n" + clamp, **limit)
    head = tree(old="from app.new import clamp\n", new=guarded + clamp, **limit)
    assert found(base, head, "rebound")[0] == (
        "clamp",
        "Limit: app.limits.Limit -> app.limits.Limit (type checking only)",
    )
    note = "def clamp(value: 'Limit'):\n    return value\n"
    assert prove(tree(old=guarded + note, **limit), tree(new=guarded + note, **limit)).passed


def test_the_last_binding_in_a_module_body_is_the_one_readers_get() -> None:
    homes = {"a": "def helper():\n    return 1\n", "b": "def helper():\n    return 2\n"}
    use = "\ndef use():\n    return helper()\n"
    first, second = "from app.b import helper\n", "from app.a import helper\n"
    assert found(
        tree(c=first + second + use, **homes), tree(c=second + first + use, **homes), "rebound"
    )[0] == (
        "use",
        "helper: app.a.helper -> app.b.helper",
    )
    read = "def read():\n    return TIMEOUT\n"
    base = tree(old="TIMEOUT = 3\nTIMEOUT = 50\n" + read)
    head = tree(old="from app.new import TIMEOUT\nTIMEOUT = 3\n" + read, new="TIMEOUT = 50\n")
    assert ("read", "TIMEOUT: app.new.TIMEOUT | app.old.TIMEOUT -> app.old.TIMEOUT") in found(
        base, head, "rebound"
    )
    branch = "try:\n    from app.a import helper\nexcept ImportError:\n    helper = None\n"
    assert prove(tree(c=branch + use, **homes), tree(d=branch + use, **homes)).passed


@pytest.mark.parametrize("hook", ["__getattr__", "__dir__"])
def test_a_module_keeps_the_function_that_answers_for_missing_names(hook: str) -> None:
    lazy = f"def {hook}(name=None):\n    return []\n"
    head = tree(old=ONE, new=lazy)
    assert kinds(prove(tree(old=ONE + lazy), head)) == [("vanished", f"app.old.{hook}")]
    assert kinds(prove(tree(old=ONE, new=ONE + "\n"), tree(old=ONE, new=ONE + lazy)))[-1] == (
        "appeared",
        f"app.new.{hook}",
    )
