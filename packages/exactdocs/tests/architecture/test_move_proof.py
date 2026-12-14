"""A pure move keeps every top-level statement; anything else is named in the verdict."""

import pytest

from move_cases import found, kinds, tree
from moveproof import prove

HELPERS = '''"""Helpers."""

import re
from functools import cache
from typing import Final

__all__ = ["parse"]

LIMIT: Final[int] = 3
"""Most retries."""


@cache
def parse(text: str, *, strict: bool = False) -> list[str]:
    """Split text.

    Returns:
        The words.
    """
    return re.split(r"\\s+", text)[:LIMIT]


class Reader:
    """Reads."""

    def read(self) -> str:
        return parse("a b")[0]
'''


def test_definitions_moved_to_another_module_are_a_pure_move() -> None:
    head = tree(
        old='"""Facade."""\n\nfrom app.new import LIMIT, Reader, parse\n\n__all__ = ("parse",)\n',
        new=HELPERS.replace("Helpers.", "Their new home.").replace("\n\n\n@cache", "\n@cache"),
    )
    verdict = prove(tree(old=HELPERS), head)
    assert verdict.passed
    assert [(move.name, move.base, move.head) for move in verdict.moved] == [
        ("LIMIT", "packages/app/src/app/old.py:9", "packages/app/src/app/new.py:9"),
        ("parse", "packages/app/src/app/old.py:14", "packages/app/src/app/new.py:12"),
        ("Reader", "packages/app/src/app/old.py:23", "packages/app/src/app/new.py:21"),
    ]


@pytest.mark.parametrize(
    ("before", "after"),
    [
        ("[:LIMIT]", "[: LIMIT + 1]"),
        ("text: str", "source: str"),
        ("strict: bool = False", "strict: bool = True"),
        ("-> list[str]", "-> list"),
        ("@cache\n", ""),
        ('    """Split text.\n\n    Returns:\n        The words.\n    """\n', ""),
    ],
    ids=["body", "parameter", "default", "annotation", "decorator", "docstring"],
)
def test_a_changed_definition_is_not_a_move(before: str, after: str) -> None:
    assert before in HELPERS
    verdict = prove(tree(old=HELPERS), tree(new=HELPERS.replace(before, after)))
    assert not verdict.passed
    assert kinds(verdict) == [("changed", "parse")]
    (finding,) = verdict.discrepancies
    assert finding.base == "packages/app/src/app/old.py:14"
    assert finding.detail.startswith("--- packages/app/src/app/old.py:14\n+++ packages/app")
    assert "\n-" in finding.detail


def test_a_new_definition_cannot_pass_as_a_move() -> None:
    renamed = HELPERS.replace("def parse", "def split").replace('parse("a b")', 'split("a b")')
    verdict = prove(tree(old=HELPERS), tree(new=renamed))
    assert kinds(verdict) == [
        ("changed", "Reader"),
        ("vanished", "parse"),
        ("appeared", "split"),
    ]
    kept = prove(tree(old=HELPERS), tree(old=HELPERS, new="def fresh():\n    return 1\n"))
    assert kinds(kept) == [("appeared", "fresh")]
    assert kept.discrepancies[0].head == "packages/app/src/app/new.py:1"
    assert kept.discrepancies[0].detail == "def fresh():"


def test_every_copy_needs_its_own_counterpart() -> None:
    helper = "def helper():\n    return 1\n"
    copied = prove(tree(a=helper), tree(a=helper + "\n", b=helper))
    assert kinds(copied) == [("duplicated", "helper")]
    assert copied.discrepancies[0].head == "packages/app/src/app/b.py:1"
    merged = prove(tree(a=helper, b=helper), tree(c=helper))
    assert kinds(merged) == [("vanished", "helper")]
    assert [move.base for move in merged.moved] == ["packages/app/src/app/a.py:1"]
    assert prove(tree(a=helper, b=helper), tree(c=helper, d=helper)).passed


def test_a_dropped_attribute_docstring_is_a_change() -> None:
    verdict = prove(tree(old=HELPERS), tree(new=HELPERS.replace('"""Most retries."""\n', "")))
    assert kinds(verdict) == [("changed", "LIMIT")]
    assert '-"""Most retries."""' in verdict.discrepancies[0].detail


def test_module_initialization_is_compared_without_a_name() -> None:
    setup = "import ext\n\next.register(1)\nif ext.debug:\n    ext.trace()\n"
    left = "import app.b\n"
    assert prove(tree(a=setup), tree(a=left, b=setup)).passed
    verdict = prove(tree(a=setup), tree(a=left, b=setup.replace("register(1)", "register(2)")))
    assert [(f.kind, f.name, f.detail) for f in verdict.discrepancies] == [
        ("vanished", "<statement>", "ext.register(1)"),
        ("appeared", "<statement>", "ext.register(2)"),
    ]


def test_layout_and_imports_may_change() -> None:
    head = HELPERS.replace("import re\n", "import re\nimport os\n")
    head = head.replace('__all__ = ["parse"]', "__all__ = (\n    'parse',\n)")
    head = head.replace('return parse("a b")[0]', "return parse(\n            'a b'\n        )[0]")
    verdict = prove(tree(old=HELPERS), tree(old=head.replace("Helpers.", "Other.")))
    assert verdict.passed
    assert verdict.compared == 3
    assert verdict.moved == ()


USER = '''from json import loads


def read(text):
    """Read."""
    return [loads(line) for line in text.splitlines() if open]
'''


def rebound(base: dict[str, str], head: dict[str, str]) -> list[tuple[str, str]]:
    return found(base, head, "rebound")


def test_an_unchanged_body_cannot_read_a_different_import() -> None:
    swapped = USER.replace("from json", "from pickle")
    expected = [("read", "loads: json.loads -> pickle.loads")]
    assert rebound(tree(a=USER), tree(b=swapped)) == expected
    offered = ("app.a.loads", "json.loads -> pickle.loads")
    assert rebound(tree(a=USER), tree(a=swapped)) == [*expected, offered]
    shadowed = USER + "\n\ndef open():\n    return 0\n"
    assert rebound(tree(a=USER), tree(a=shadowed)) == [("read", "open: builtin -> app.a.open")]
    assert ("appeared", "open") in kinds(prove(tree(a=USER), tree(a=shadowed)))


def test_names_read_at_module_scope_are_followed_too() -> None:
    source = (
        "from app.base import Base, mark\n\n"
        "@mark\nclass Reader(Base):\n    pass\n\nLIMIT = Base.limit\n"
    )
    bases = {"base": "class Base: ...\ndef mark(cls): ...\n", "other": "class Base: ...\n"}
    head = source.replace("import Base, mark", "import mark\nfrom app.other import Base")
    assert rebound(tree(a=source, **bases), tree(b=head, **bases)) == [
        ("Reader", "Base: app.base.Base -> app.other.Base"),
        ("LIMIT", "Base: app.base.Base -> app.other.Base"),
    ]


def test_a_name_that_moved_along_is_still_the_same_name() -> None:
    helper = "def loads(line):\n    return line\n"
    user = USER.replace("from json import loads\n", "")
    head = tree(
        a="from app.parsing import loads\nfrom app.reading import read\n",
        parsing=helper,
        reading="from app.a import loads\n" + user,
    )
    assert prove(tree(a=helper + user), head).passed


def test_a_local_name_is_not_a_module_binding() -> None:
    source = "def read(loads, text):\n    return [loads(part) for part in text]\n"
    assert prove(tree(a=source), tree(b="from json import loads\n\n" + source)).passed


def test_a_statement_reading_its_module_identity_changes_when_moved() -> None:
    source = "import os\n\nNAME = os.fspath(__name__)\n"
    left = "import app.b\n"
    assert rebound(tree(a=source), tree(a=left, b=source)) == [("NAME", "__name__: app.a -> app.b")]
    assert prove(tree(a=source), tree(a="import os\n" + source)).passed
    described = '"""About."""\n\ndef about():\n    return __doc__\n'
    (finding,) = rebound(tree(a=described), tree(a=described.replace("About.", "Else.")))
    assert finding[0] == "about"
    assert finding[1].startswith("__doc__: docstring ")
