"""A statement that acts on import still has to run, and in its turn."""

import pytest

from move_cases import found, tree
from moveproof import prove

START = "from dataclasses import dataclass\nfrom app.reg import Hooked, Plain, register\n"
REG = {
    "reg": (
        "def register(value):\n    return value\n\n"
        "class Hooked:\n    def __init_subclass__(cls):\n        register(cls)\n\n"
        "class Plain:\n    pass\n"
    ),
    "main": "import app.cli\n",
}


@pytest.mark.parametrize(
    "acting",
    [
        "register(1)\n",
        "@register\ndef job():\n    return 1\n",
        "class Job(Hooked):\n    pass\n",
        "JOB = register(1)\n",
        "class Job:\n    @register\n    def run(self):\n        return 1\n",
        "register.jobs = 1\n",
        "Plain.jobs['a'] = 1\n",
    ],
    ids=[
        "call",
        "decorator",
        "hooked-base",
        "assigned-call",
        "method-decorator",
        "attribute",
        "item",
    ],
)
def test_a_statement_that_acts_cannot_move_where_nothing_loads_it(acting: str) -> None:
    base = tree(cli=START + acting, **REG)
    extra = {"extra": START + acting}
    assert found(base, tree(cli=START, **extra, **REG), "unloaded")[0][1] == (
        "nothing that imported app.cli imports app.extra, so it may never run"
    )
    assert prove(base, tree(cli=START + "import app.extra\n", **extra, **REG)).passed
    carried = {**REG, "main": "import app.cli\nimport app.extra\n"}
    assert prove(base, tree(cli=START, **extra, **carried)).passed


@pytest.mark.parametrize(
    "inert",
    [
        "def job():\n    return 1\n",
        "class Job(Plain):\n    pass\n",
        "@dataclass(frozen=True)\nclass Job:\n    size: int = 1\n",
        "LIMITS = frozenset({1, 2})\n",
        "class JobError(ValueError):\n    pass\n",
    ],
    ids=["def", "plain-base", "dataclass", "constant", "exception"],
)
def test_a_statement_that_only_defines_may_move_anywhere(inert: str) -> None:
    assert prove(tree(cli=START + inert, **REG), tree(cli=START, extra=START + inert, **REG)).passed


def test_statements_that_act_keep_their_turn_across_modules() -> None:
    base = tree(cli=START + "register(1)\nregister(2)\n", **REG)
    extra = {"extra": START + "register(1)\n"}
    late = tree(cli=START + "register(2)\nimport app.extra\n", **extra, **REG)
    assert ("<statement>", "now runs before <statement> (register(1))") in found(
        base, late, "reordered"
    )
    assert prove(base, tree(cli=START + "import app.extra\nregister(2)\n", **extra, **REG)).passed
    apart = tree(
        cli=START + "register(2)\n", **extra, **{**REG, "main": "import app.cli, app.extra\n"}
    )
    assert found(base, apart, "reordered") == [
        ("<statement>", "app.cli no longer imports it, so its turn is unknown")
    ]


def test_each_new_module_may_create_its_own_logger() -> None:
    logged = "import logging\n\nlogger = logging.getLogger(__name__)\n"
    first, second = "def a():\n    return logger\n", "def b():\n    return logger\n"
    other = "from logging import getLogger\n\nlogger = getLogger(__name__)\n"
    head = tree(old="from app.one import a\nfrom app.two import b\n", one=logged + first)
    assert prove(tree(old=logged + first + second), {**head, **tree(two=other + second)}).passed
    named = other.replace("__name__", "'app'")
    assert found(
        tree(old=logged + first + second), {**head, **tree(two=named + second)}, "appeared"
    ) == [("logger", "logger = getLogger('app')")]


def test_an_import_that_brings_a_name_back_may_stand_among_the_imports() -> None:
    helper = "def helper():\n    return os, json\n"
    base = "import os\n\nFIRST = 1\nimport json\n\n" + helper
    head = base.replace(helper, "from app.b import helper\n")
    assert prove(tree(a=base), tree(a=head, b="import json\nimport os\n\n" + helper)).passed
    used = "def helper():\n    return 1\n\nVALUE = helper()\n"
    late = tree(a="VALUE = helper()\nfrom app.b import helper\n", b="def helper():\n    return 1\n")
    assert found(tree(a=used), late, "reordered") == [
        ("VALUE", "now runs before the import that brings back helper")
    ]
