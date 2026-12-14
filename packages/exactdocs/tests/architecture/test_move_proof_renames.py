"""A file that git calls renamed is the same module under a new name."""

from pathlib import Path

import pytest

from fixture_repo import git
from move_cases import SRC, commit, found, tree
from moveproof import prove
from prove_move import main

TRANSPORT = "import ext\n\nclass Transport(ext.BaseTransport):\n    pass\n"
CLIENT = "from app.a import Transport\n\ndef client():\n    return Transport()\n"
BASE = tree(
    a=TRANSPORT + "\nfrom app.b import client\n\ndef back():\n    return client\n", b=CLIENT
)
HEAD = tree(
    {
        "pkg/__init__": "",
        "pkg/a": BASE[f"{SRC}/a.py"].replace("app.b", "app.pkg.b"),
        "pkg/b": CLIENT.replace("app.a", "app.pkg.a"),
    }
)
RENAMES = {f"{SRC}/{name}.py": f"{SRC}/pkg/{name}.py" for name in ("a", "b")}


def test_two_modules_that_import_each_other_can_be_renamed_together() -> None:
    assert prove(BASE, HEAD, RENAMES).passed
    dropped = {**HEAD, **tree({"pkg/b": "def client():\n    return 1\n"})}
    assert found(BASE, dropped, "unloaded", RENAMES) == [
        ("Transport", "app.b does not load app.pkg.a as importing app.a did, so it may never run")
    ]


def test_a_module_nothing_imported_can_be_renamed_whole() -> None:
    base, head = tree(a=TRANSPORT), tree({"pkg/__init__": "", "pkg/a": TRANSPORT})
    assert prove(base, head, {f"{SRC}/a.py": f"{SRC}/pkg/a.py"}).passed
    split = tree({"pkg/__init__": "", "pkg/a": TRANSPORT, "a": "import ext\n"})
    assert found(tree(a=TRANSPORT), split, "unloaded") == [
        ("Transport", "nothing imported app.a, so nothing shows that app.pkg.a is loaded")
    ]


def test_an_alias_of_a_renamed_module_is_the_same_module() -> None:
    lib = "def helper():\n    return 1\n"
    user = "from app import lib_mod as lib\n\ndef use():\n    return lib.helper(), lib\n"
    base = tree(lib_mod=lib, other=lib, user=user)
    head = tree(
        {"pkg/__init__": "", "pkg/lib_mod": lib},
        other=lib,
        user=user.replace("from app import", "from app.pkg import"),
    )
    renames = {f"{SRC}/lib_mod.py": f"{SRC}/pkg/lib_mod.py"}
    assert prove(base, head, renames).passed
    assert found(base, head, "rebound")[0] == ("use", "lib: app.lib_mod -> app.pkg.lib_mod")
    swapped = {**head, **tree(user=user.replace("lib_mod as lib", "other as lib"))}
    assert found(base, swapped, "rebound", renames)[0] == (
        "use",
        "lib: app.pkg.lib_mod -> app.other",
    )


def test_each_renamed_module_keeps_its_own_copy_of_a_statement() -> None:
    logged = (
        "import logging\n\nlogger = logging.getLogger('app')\n\ndef {name}():\n    return logger\n"
    )
    base = tree(a=logged.format(name="one"), b=logged.format(name="two"))
    head = tree({"pkg/a": logged.format(name="one"), "pkg/b": logged.format(name="two")})
    assert prove(base, head, RENAMES).passed


def test_a_file_git_calls_renamed_keeps_its_old_name_when_another_file_takes_it() -> None:
    main_module = "from app.lib import Transport\n\ndef run():\n    return Transport\n"
    base = tree(cli=main_module, lib=TRANSPORT)
    head = tree(
        {
            "cli/__init__": "",
            "cli/main": main_module.replace("app.lib", "app.cli.lib"),
            "cli/lib": TRANSPORT,
        }
    )
    renames = {f"{SRC}/cli.py": f"{SRC}/cli/main.py", f"{SRC}/lib.py": f"{SRC}/cli/lib.py"}
    assert prove(base, head, renames).passed


def test_the_recipe_asks_git_which_files_were_renamed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    git("init", cwd=tmp_path)
    monkeypatch.chdir(tmp_path)
    base = commit(tmp_path, BASE)
    for path in BASE:
        (tmp_path / path).unlink()
    commit(tmp_path, HEAD)
    assert main(["--base", base]) == 0
