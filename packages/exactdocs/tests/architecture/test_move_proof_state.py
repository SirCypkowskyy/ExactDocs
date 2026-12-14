"""A statement that reads state on import still runs after everything that filled it."""

import pytest

from move_cases import found, tree
from moveproof import prove

PLUGIN = (
    "from enum import Enum\n\n"
    "class Plugin:\n    registry: dict[str, type] = {}\n    kind = 'plugin'\n\n"
    "    def __init_subclass__(cls) -> None:\n        Plugin.registry[cls.__name__] = cls\n\n"
    "class Color(Enum):\n    RED = 1\n"
)
START = "from app.base import Color, Plugin\n"
MARKDOWN = "\nclass Markdown(Plugin):\n    pass\n\n"
REGISTRY = {"registry": "PARSERS = {}\n"}
HANDLERS = "from app.registry import PARSERS\n\ndef md(text):\n    return text\n\n"
READER = "from app.registry import PARSERS\n\nSUPPORTED = frozenset(PARSERS)\n"
OVERTAKEN = "reads state on import and may now run before"


def hoisted(reader: str) -> tuple[dict[str, str], dict[str, str]]:
    """Move a statement out of ``app.old`` and import it back above the subclass."""
    base = tree(base=PLUGIN, old=START + MARKDOWN + reader)
    old = START + "from app.names import NAMES\n" + MARKDOWN
    return base, tree(base=PLUGIN, old=old, names=START + "\n" + reader)


@pytest.mark.parametrize(
    "reader",
    [
        "NAMES = tuple(Plugin.registry)\n",
        "NAMES = Plugin.registry\n",
        "NAMES = tuple(vars(Plugin))\n",
        "NAMES = Plugin.__subclasses__\n",
        "def NAMES(known=Plugin.registry):\n    return known\n",
    ],
    ids=["call", "attribute", "vars", "inherited", "default"],
)
def test_what_is_read_from_a_class_can_change(reader: str) -> None:
    base, head = hoisted(reader)
    assert [name for name, _ in found(base, head, "reordered")] == ["NAMES"]
    filled = START + "\nPlugin.registry['md'] = str\n"
    late = filled.replace("\n\n", "\nfrom app.names import NAMES\n\n")
    head = tree(base=PLUGIN, old=late, names=START + "\n" + reader)
    base = tree(base=PLUGIN, old=filled + reader)
    assert [name for name, _ in found(base, head, "reordered")] == ["NAMES"]


@pytest.mark.parametrize(
    "fixed",
    [
        "NAMES = (Plugin,)\n",
        "NAMES = Plugin.kind\n",
        "NAMES = Plugin.__init_subclass__\n",
        "NAMES = Color.RED\n",
        "NAMES = Color.RED.value\n",
    ],
    ids=["class", "literal", "method", "member", "member-value"],
)
def test_a_class_itself_and_what_its_body_sets_once_stay_the_same(fixed: str) -> None:
    assert prove(*hoisted(fixed)).passed


def test_an_import_above_a_reader_may_fill_what_it_reads() -> None:
    old = "from app.handlers import md\n" + READER
    base = tree(old=old, handlers=HANDLERS + "PARSERS['md'] = md\n", **REGISTRY)
    sorted_imports = "from app.formats import SUPPORTED\nfrom app.handlers import md\n"
    head = {**base, **tree(old=sorted_imports, formats=READER)}
    assert found(base, head, "reordered") == [("SUPPORTED", f"{OVERTAKEN} app.handlers is loaded")]
    kept = "from app.handlers import md\nfrom app.formats import SUPPORTED\n"
    assert prove(base, {**base, **tree(old=kept, formats=READER)}).passed
    carried = tree(old=sorted_imports, formats="from app.handlers import md\n" + READER)
    assert prove(base, {**base, **carried}).passed
    below = READER + "from app.handlers import md\n"
    assert (f"{OVERTAKEN} app.handlers is loaded") in [
        detail for _, detail in found(base, {**base, **tree(old=below)}, "reordered")
    ]


def test_an_import_of_a_module_that_only_defines_fills_nothing() -> None:
    base = tree(old="from app.handlers import md\n" + READER, handlers=HANDLERS, **REGISTRY)
    sorted_imports = "from app.formats import SUPPORTED\nfrom app.handlers import md\n"
    assert prove(base, {**base, **tree(old=sorted_imports, formats=READER)}).passed


def test_a_module_that_fills_state_is_followed_to_its_new_name() -> None:
    old = "from app.handlers import md\n" + READER
    base = tree(old=old, handlers=HANDLERS + "PARSERS['md'] = md\n", **REGISTRY)
    renamed = old.replace("app.handlers", "app.pkg.handlers")
    head = tree(
        {"pkg/__init__": "", "pkg/handlers": base["packages/app/src/app/handlers.py"]},
        old=renamed,
        **REGISTRY,
    )
    renames = {"packages/app/src/app/handlers.py": "packages/app/src/app/pkg/handlers.py"}
    assert prove(base, head, renames).passed


def test_what_a_call_hands_out_may_be_shared() -> None:
    level = "LEVEL = logging.getLogger('app').level\n"
    quiet = "import logging\n\nlogging.getLogger('app').setLevel(logging.ERROR)\n"
    late = quiet.replace("\n\n", "\nfrom app.new import LEVEL\n\n")
    head = tree(old=late, new="import logging\n\n" + level)
    assert found(tree(old=quiet + level), head, "reordered") == [
        (
            "LEVEL",
            f"{OVERTAKEN} <statement> (logging.getLogger('app').setLevel(logging.ERROR))",
        )
    ]
    own = "from pathlib import Path\n\nROOT = Path('/srv').parent\nSEP = ', '.join(('a', 'b'))[0]\n"
    start = "import logging\nfrom pathlib import Path\n"
    moved = start + "from app.new import ROOT, SEP\n\n" + quiet.partition("\n\n")[2]
    assert prove(
        tree(old=start + quiet.partition("\n\n")[2] + own.partition("\n\n")[2]),
        tree(old=moved, new=own),
    ).passed
