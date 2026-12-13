"""A pure move keeps every top-level statement; anything else is named in the verdict."""

import json
from pathlib import Path, PurePosixPath

import pytest

from archcheck import check, parse
from archcheck.report import analyze
from fixture_repo import git
from moveproof import prove
from moveproof.constants import VERDICT
from prove_move import main

HELPERS = '''"""Helpers."""

import re
from functools import cache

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


def tree(**files: str) -> dict[str, str]:
    return {f"packages/app/src/app/{name}.py": source for name, source in files.items()}


def kinds(verdict) -> list[tuple[str, str]]:
    return [(finding.kind, finding.name) for finding in verdict.discrepancies]


def test_definitions_moved_to_another_module_are_a_pure_move() -> None:
    head = tree(
        old='"""Facade."""\n\nfrom app.new import LIMIT, Reader, parse\n\n__all__ = ["parse"]\n',
        new=HELPERS.replace("Helpers.", "Their new home.").replace("\n\n\n@cache", "\n@cache"),
    )
    verdict = prove(tree(old=HELPERS), head)
    assert verdict.mechanical
    assert [(move.name, move.base, move.head) for move in verdict.moved] == [
        ("LIMIT", "packages/app/src/app/old.py:6", "packages/app/src/app/new.py:6"),
        ("parse", "packages/app/src/app/old.py:11", "packages/app/src/app/new.py:9"),
        ("Reader", "packages/app/src/app/old.py:20", "packages/app/src/app/new.py:18"),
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
    assert not verdict.mechanical
    assert kinds(verdict) == [("changed", "parse")]
    (finding,) = verdict.discrepancies
    assert finding.base == "packages/app/src/app/old.py:11"
    assert finding.detail.startswith("--- packages/app/src/app/old.py:11\n+++ packages/app")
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
    assert prove(tree(a=helper, b=helper), tree(c=helper, d=helper)).mechanical


def test_a_dropped_attribute_docstring_is_a_change() -> None:
    verdict = prove(tree(old=HELPERS), tree(new=HELPERS.replace('"""Most retries."""\n', "")))
    assert kinds(verdict) == [("changed", "LIMIT")]
    assert '-"""Most retries."""' in verdict.discrepancies[0].detail


def test_module_initialization_is_compared_without_a_name() -> None:
    setup = "import app\n\napp.register(1)\nif app.debug:\n    app.trace()\n"
    assert prove(tree(a=setup), tree(b=setup)).mechanical
    verdict = prove(tree(a=setup), tree(b=setup.replace("register(1)", "register(2)")))
    assert [(f.kind, f.name, f.detail) for f in verdict.discrepancies] == [
        ("vanished", "<statement>", "app.register(1)"),
        ("appeared", "<statement>", "app.register(2)"),
    ]


def test_layout_imports_and_exports_may_change() -> None:
    head = HELPERS.replace("import re\n", "import re\nimport os\n\n__all__ = ['parse']\n")
    head = head.replace('return parse("a b")[0]', "return parse(\n            'a b'\n        )[0]")
    verdict = prove(tree(old=HELPERS), tree(old=head.replace("Helpers.", "Other.")))
    assert verdict.mechanical
    assert verdict.compared == 3
    assert verdict.moved == ()


USER = '''from json import loads


def read(text):
    """Read."""
    return [loads(line) for line in text.splitlines() if open]
'''


def rebound(base: dict[str, str], head: dict[str, str]) -> list[tuple[str, str]]:
    found = prove(base, head).discrepancies
    return [(finding.name, finding.detail) for finding in found if finding.kind == "rebound"]


def test_an_unchanged_body_cannot_read_a_different_import() -> None:
    swapped = USER.replace("from json", "from pickle")
    expected = [("read", "loads: json.loads -> pickle.loads")]
    assert rebound(tree(a=USER), tree(b=swapped)) == expected
    assert rebound(tree(a=USER), tree(a=swapped)) == expected
    shadowed = USER + "\n\ndef open():\n    return 0\n"
    assert rebound(tree(a=USER), tree(a=shadowed)) == [("read", "open: builtin -> app.a.open")]
    assert prove(tree(a=USER), tree(a=shadowed)).discrepancies[-1].kind == "appeared"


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
        a="from app.parsing import loads\nfrom app.reading import read\n\n__all__ = ['read']\n",
        parsing=helper,
        reading="from app.a import loads\n" + user,
    )
    assert prove(tree(a=helper + user), head).mechanical


def test_a_local_name_is_not_a_module_binding() -> None:
    source = "def read(loads, text):\n    return [loads(part) for part in text]\n"
    assert prove(tree(a=source), tree(b="from json import loads\n\n" + source)).mechanical


def test_a_statement_reading_its_module_identity_changes_when_moved() -> None:
    source = "import logging\n\nlogger = logging.getLogger(__name__)\n"
    assert rebound(tree(a=source), tree(b=source)) == [
        ("logger", "__name__: app.a.__name__ -> app.b.__name__")
    ]
    assert prove(tree(a=source), tree(a="import os\n" + source)).mechanical


def commit(root: Path, files: dict[str, str]) -> str:
    for path, source in files.items():
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        (root / path).write_text(source, encoding="utf-8")
    git("add", "-A", cwd=root)
    git("-c", "user.name=T", "-c", "user.email=t@example.com", "commit", "-m", "x", cwd=root)
    return git("rev-parse", "HEAD", cwd=root)


def test_the_recipe_writes_a_verdict_for_two_commits(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    git("init", cwd=tmp_path)
    base = commit(tmp_path, {**tree(old=HELPERS), "README.md": "one\n"})
    (tmp_path / "packages/app/src/app/old.py").unlink()
    moved = commit(tmp_path, {**tree(new=HELPERS), "README.md": "two\n"})
    monkeypatch.chdir(tmp_path)

    assert main(["--base", base]) == 0
    verdict = json.loads((tmp_path / VERDICT).read_text(encoding="utf-8"))
    assert verdict["base"] == base
    assert verdict["head"] == moved
    assert verdict["mechanical"] is True
    assert verdict["compared"] == 3
    assert [move["name"] for move in verdict["moved"]] == ["LIMIT", "parse", "Reader"]
    assert verdict["discrepancies"] == []
    assert verdict["unchecked"] == ["README.md"]
    output = capsys.readouterr().out
    assert "1 changed files outside packages/*/src/**/*.py not compared." in output
    assert output.endswith(f"Pure move: yes. Verdict in {VERDICT}\n")

    edited = commit(tmp_path, tree(new=HELPERS.replace("strict: bool = False", "strict: int = 0")))
    assert main(["--base", base, "--head", edited]) == 1
    verdict = json.loads((tmp_path / VERDICT).read_text(encoding="utf-8"))
    assert verdict["mechanical"] is False
    assert [(f["kind"], f["name"]) for f in verdict["discrepancies"]] == [("changed", "parse")]
    output = capsys.readouterr().out
    assert "+def parse(text: str, *, strict: int = 0) -> list[str]:" in output
    assert "Pure move: no, 1 discrepancy" in output

    assert main(["--base", "missing"]) == 2
    assert "missing" in capsys.readouterr().err


def test_the_move_proof_follows_the_repository_rules() -> None:
    here = Path(__file__).parent
    files = [*sorted((here / "moveproof").glob("*.py")), here / "prove_move.py"]
    assert len(files) == 8
    modules = [
        parse(
            PurePosixPath("packages/exactdocs/src") / file.relative_to(here),
            file.read_text(encoding="utf-8"),
        )
        for file in files
    ]
    assert [str(violation) for violation in check(modules)] == []
    assert analyze(modules).diagnostics == []
