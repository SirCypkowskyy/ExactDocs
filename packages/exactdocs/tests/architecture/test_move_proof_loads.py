"""Importing a module that exists on both sides loads what it loaded before."""

from move_cases import found, tree
from moveproof import prove

ONE = "def helper():\n    return 1\n"
HEAVY = "import chromadb\n\ndef run():\n    return chromadb\n"


def test_an_import_added_to_a_package_loads_a_module_that_stayed_unloaded() -> None:
    base = tree({"pkg/__init__": '"""Package."""\n', "pkg/heavy": HEAVY, "pkg/light": ONE})
    eager = '"""Package."""\n\nfrom app.pkg.heavy import run\n'
    assert found(base, {**base, **tree({"pkg/__init__": eager})}, "loaded") == [
        (
            "from app.pkg.heavy import run",
            "importing app.pkg now loads app.pkg.heavy, which it did not before",
        )
    ]
    light = '"""Package."""\n\nfrom app.pkg.light import helper\n'
    loaded = {**base, **tree({"pkg/__init__": light, "main": "import app.pkg.light\n"})}
    assert found({**base, **tree(main="import app.pkg.light\n")}, loaded, "loaded") == [
        (
            "from app.pkg.light import helper",
            "importing app.pkg now loads app.pkg.light, which it did not before",
        )
    ]


def test_a_module_may_load_the_new_home_of_its_own_statements() -> None:
    old = "import json\n\n" + ONE + "\ndef other():\n    return json\n"
    head = tree(
        old="import json\nfrom app.new import helper\n\ndef other():\n    return json\n", new=ONE
    )
    assert prove(tree(old=old), head).passed
    foreign = tree(old=old, third=HEAVY)
    taken = tree(
        old=old.replace("import json\n", "import json\nfrom app.fresh import run\n"),
        third="from app.fresh import run\n",
        fresh=HEAVY,
    )
    assert found(foreign, taken, "loaded") == [
        (
            "from app.fresh import run",
            "importing app.old now loads app.fresh, which it did not before",
        )
    ]


def test_a_new_import_of_an_installed_package_is_reported_once() -> None:
    plain = "import os\n\n" + ONE
    extra = plain.replace("import os\n", "import os\nimport re\nfrom google.cloud import storage\n")
    assert found(tree(a=plain), tree(a=extra), "loaded") == [
        (
            "from google.cloud import storage",
            "importing app.a now loads google.cloud, which it did not before",
        )
    ]
    via = tree(
        a=plain.replace("import os\n", "import os\nimport app.b\n"), b="import google.cloud\n"
    )
    assert prove({**tree(a=plain), **tree(b="import google.cloud\n")}, via).passed is False
    assert prove(via, {**via, **tree(a=via["packages/app/src/app/a.py"] + "\n")}).passed


def test_a_package_on_the_way_counts_for_what_its_init_runs() -> None:
    user = "from app.deep.leaf import helper\n"
    base = tree({"deep/__init__": "", "deep/leaf": ONE, "deep/side": HEAVY}, user="")
    assert prove(base, {**base, **tree(user=user)}).passed is False
    quiet = tree(
        {"deep/__init__": "", "deep/leaf": ONE, "deep/side": HEAVY}, user="import app.deep.leaf\n"
    )
    assert prove(quiet, {**quiet, **tree(user="import app.deep.leaf\n" + user)}).passed


def test_a_move_into_a_module_that_only_defines_may_leave_a_name_behind() -> None:
    other = "\ndef other():\n    return 1\n"
    kept = "def kept():\n    return 0\n\n"
    behind = "from app.models import helper\n" + other
    base = tree(old=ONE + other, models=kept, heavy=HEAVY)
    assert prove(base, {**base, **tree(old=behind, models=kept + ONE)}).passed
    acting = tree(old=ONE + other, models="print('loaded')\n" + kept)
    assert found(acting, tree(old=behind, models="print('loaded')\n" + kept + ONE), "loaded") == [
        (
            "from app.models import helper",
            "importing app.old now loads app.models, which it did not before",
        )
    ]
    reaching = "from app.heavy import run\n\n" + kept
    assert [
        detail
        for _, detail in found(
            {**base, **tree(models=reaching)},
            {**base, **tree(old=behind, models=reaching + ONE)},
            "loaded",
        )
    ] == ["importing app.old now loads app.heavy, which it did not before"]


def test_a_destination_that_reads_state_is_not_loaded_any_earlier() -> None:
    handlers = (
        "from app.registry import PARSERS\n\ndef md(text):\n    return text\n\nPARSERS['md'] = md\n"
    )
    describe = "\ndef describe():\n    return 'x'\n"
    formats = "from app.registry import PARSERS\n\nSUPPORTED = frozenset(PARSERS)\n"
    main = "import app.handlers\nfrom app.formats import SUPPORTED\n"
    base = tree(registry="PARSERS = {}\n", main=main, handlers=handlers + describe, formats=formats)
    behind = "from app.formats import describe\n" + handlers
    assert found(base, {**base, **tree(handlers=behind, formats=formats + describe)}, "loaded") == [
        (
            "from app.formats import describe",
            "importing app.handlers now loads app.formats, which it did not before",
        )
    ]
