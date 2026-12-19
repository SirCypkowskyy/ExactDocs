"""The recipe reads two commits from Git and never leaves a verdict it could not prove."""

import json
from pathlib import Path, PurePosixPath

import pytest

import prove_move
from archcheck import check, parse
from archcheck.report import analyze
from archcheck.rules import Rule
from fixture_repo import git
from move_cases import SRC, commit, tree
from moveproof.constants import VERDICT
from prove_move import main

HELPER = "def helper(value: int = 1) -> int:\n    return value\n"


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, str]:
    git("init", cwd=tmp_path)
    monkeypatch.chdir(tmp_path)
    return tmp_path, commit(
        tmp_path, {**tree(old=HELPER), "README.md": "one\n", "docs/a.md": "a\n"}
    )


def verdict(root: Path) -> dict:
    return json.loads((root / VERDICT).read_text(encoding="utf-8"))


def test_the_recipe_writes_a_verdict_for_two_commits(repo, capsys) -> None:
    root, base = repo
    (root / SRC / "old.py").unlink()
    moved = commit(root, {**tree(new=HELPER), "README.md": "two\n", "docs/a.md": "b\n"})

    assert main(["--base", base]) == 0
    assert verdict(root) == {
        "base": base,
        "head": moved,
        "passed": True,
        "compared": 1,
        "moved": [
            {
                "kind": "moved",
                "name": "helper",
                "base": f"{SRC}/old.py:1",
                "head": f"{SRC}/new.py:1",
                "detail": "def helper(value: int = 1) -> int:",
            }
        ],
        "discrepancies": [],
        "unchecked": ["README.md", "docs/a.md"],
    }
    output = capsys.readouterr().out
    assert "2 changed files outside packages/*/src/**/*.py not compared:\n" in output
    assert "\n    README.md\n    docs/a.md\n" in output
    assert output.endswith(f"No move discrepancies found. Verdict in {VERDICT}\n")

    edited = commit(root, tree(new=HELPER.replace("value: int = 1", "value: int = 2")))
    assert main(["--base", base, "--head", edited]) == 1
    assert [(f["kind"], f["name"]) for f in verdict(root)["discrepancies"]] == [
        ("changed", "helper")
    ]
    output = capsys.readouterr().out
    assert "+def helper(value: int = 2) -> int:" in output
    assert "\n1 move discrepancy found. Verdict in" in output


def test_a_file_hidden_from_archives_is_still_read(repo) -> None:
    root, base = repo
    hidden = f"{SRC}/old.py export-ignore\n"
    head = commit(
        root, {**tree(old=HELPER.replace("return value", "return 0")), ".gitattributes": hidden}
    )
    assert main(["--base", base, "--head", head]) == 1
    assert [(f["kind"], f["name"]) for f in verdict(root)["discrepancies"]] == [
        ("changed", "helper")
    ]


def test_a_comparison_that_proves_nothing_is_not_a_pass(repo, capsys) -> None:
    root, base = repo
    cases = {"the same commit": (base, base, "no change to prove")}
    docs = commit(root, {"README.md": "two\n"})
    cases["no source changed"] = (base, docs, "nothing was proved")
    cases["a head behind its base"] = (docs, base, "no change to prove")
    cases["a missing revision"] = ("missing", docs, "missing")
    broken = commit(root, tree(old="def helper(:\n"))
    cases["a source that does not parse"] = (docs, broken, "old.py")
    (root / SRC / "link.py").symlink_to("old.py")
    linked = commit(root, tree(old=HELPER + "\n"))
    cases["a symbolic link"] = (base, linked, "link.py at")
    (root / SRC / "link.py").unlink()
    (root / SRC / "pkg").symlink_to(".")
    cases["a linked directory"] = (base, commit(root, {}), "pkg at")
    (root / SRC / "pkg").unlink()
    twice = commit(root, tree({"old/__init__": HELPER}))
    cases["a module and a package of one name"] = (base, twice, "share an import path")
    (root / SRC / "old" / "__init__.py").unlink()
    built = commit(root, {f"{SRC}/fast.so": "\x7fELF"})
    cases["a compiled module"] = (base, built, "fast.so at")
    git("rm", "-q", f"{SRC}/fast.so", cwd=root)
    git("update-index", "--add", "--cacheinfo", f"160000,{base},{SRC}/vendored", cwd=root)
    git("-c", "user.name=T", "-c", "user.email=t@example.com", "commit", "-m", "x", cwd=root)
    cases["a submodule"] = (base, git("rev-parse", "HEAD", cwd=root), "vendored at")
    for name, (old, new, reason) in cases.items():
        (root / VERDICT).parent.mkdir(exist_ok=True)
        (root / VERDICT).write_text('{"passed": true}', encoding="utf-8")
        assert main(["--base", old, "--head", new]) == 2, name
        assert reason in capsys.readouterr().err, name
        assert not (root / VERDICT).exists(), name


def test_a_proof_that_fails_is_not_a_pass(repo, monkeypatch, capsys) -> None:
    root, base = repo
    commit(root, tree(old=HELPER + "\n"))
    monkeypatch.setattr(prove_move, "prove", lambda *_: {}["bug"])
    assert main(["--base", base]) == 2
    assert "KeyError: 'bug'" in capsys.readouterr().err
    assert not (root / VERDICT).exists()


def test_a_covered_source_the_proof_did_not_read_stops_it(repo, monkeypatch, capsys) -> None:
    root, base = repo
    commit(root, tree(old=HELPER + "\n", other=HELPER))
    read = prove_move.snapshot
    monkeypatch.setattr(
        prove_move,
        "snapshot",
        lambda root, sha: {k: v for k, v in read(root, sha).items() if "other" not in k},
    )
    assert main(["--base", base]) == 2
    assert f"could not be read: {SRC}/other.py" in capsys.readouterr().err
    assert not (root / VERDICT).exists()


ENTRY_POINTS = {
    ("modules/_exports.py", "export_lists"),
    ("modules/_files.py", "files"),
    ("modules/_imports.py", "dropped_imports"),
    ("modules/_names.py", "namespaces"),
    ("modules/_strings.py", "stale_strings"),
    ("order/_turns.py", "disorder"),
}


def test_the_move_proof_follows_the_repository_rules() -> None:
    """``single-importer`` reports only the pinned entry points, each called by ``_prove``.

    Every subpackage hands its check to that orchestrator through its ``__init__``. Moving the
    checks next to it would undo the subpackages, so these stay; any other function with one
    importer is still reported (#932).
    """
    here = Path(__file__).parent
    files = [
        *sorted((here / "moveproof").rglob("*.py")),
        here / "prove_move.py",
        here / "local_git.py",
    ]
    modules = [
        parse(
            PurePosixPath("packages/exactdocs/src") / file.relative_to(here),
            file.read_text(encoding="utf-8"),
        )
        for file in files
    ]
    assert [str(violation) for violation in check(modules)] == []
    found = analyze(modules).diagnostics
    assert [d for d in found if d.rule != Rule.SINGLE_IMPORTER] == []
    single = {
        (d.path.removeprefix("packages/exactdocs/src/moveproof/"), d.symbol)
        for d in found
        if d.rule == Rule.SINGLE_IMPORTER
    }
    assert single == ENTRY_POINTS
