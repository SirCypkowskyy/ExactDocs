"""Exercise the same comparison CI uses against an immutable Git tree."""

import json
import sys
from pathlib import Path

import pytest
import yaml

from archcheck import constants, read_sources
from archcheck.constants import DEBT
from archcheck.report import analyze
from check_debt import main, verify
from fixture_repo import git


def size(path="a.py", lines=320):
    return {"path": path, "rule": "module-size", "symbol": "lines", "value": lines, "line": 301}


def row(path="a.py", excess=20, source=""):
    origin = f"\t{source}" if source else ""
    return f"{path}\tmodule-size\tlines\t{excess}{origin}\n"


def observed(root, *diagnostics):
    for language in ("python", "web"):
        report = root / f"reports/architecture-{language}.json"
        rows = list(diagnostics) if language == "python" else []
        report.write_text(json.dumps({"diagnostics": rows}), encoding="utf-8")


def commit(root, message):
    git(
        "-c",
        "user.name=Test",
        "-c",
        "user.email=test@example.com",
        "commit",
        "-m",
        message,
        cwd=root,
    )


@pytest.fixture
def repo(tmp_path: Path):
    (tmp_path / "reports").mkdir()
    (tmp_path / DEBT).parent.mkdir(parents=True, exist_ok=True)
    (tmp_path / DEBT).write_text(row(), encoding="utf-8")
    (tmp_path / DEBT.with_name("check_debt.py")).touch()
    (tmp_path / "a.py").touch()
    (tmp_path / "a").mkdir()
    (tmp_path / "a/existing.py").touch()
    git("init", cwd=tmp_path)
    git("add", ".", cwd=tmp_path)
    commit(tmp_path, "base")
    return tmp_path, git("rev-parse", "HEAD", cwd=tmp_path)


@pytest.mark.parametrize(
    ("ledger", "items", "error"),
    [
        (row() + row("b.py"), [size(), size("b.py")], "new"),
        (row(excess=21), [size(lines=321)], "grew"),
        (row(), [], "stale"),
        (row(), [size(lines=319)], "stale"),
        ("", [size()], "unrecorded"),
        (row(excess=0), [], "invalid"),
        (row() * 2, [size()], "duplicate"),
        (row("a/b.py", 20, "a.py"), [size("a/b.py")], "numeric excess must shrink"),
        (
            row("a/existing.py", 10, "a.py"),
            [size("a/existing.py", 310)],
            "destination already existed",
        ),
        (
            row() + row("a/b.py", 10, "a.py"),
            [size(), size("a/b.py", 310)],
            "source finding still present",
        ),
        (
            row("a/b.py", 5, "a.py") + row("a/c.py", 5, "a.py"),
            [size("a/b.py", 305), size("a/c.py", 305)],
            "another destination",
        ),
        (row("other.py", 1, "a.py"), [size("other.py", 301)], "outside the split package"),
    ],
)
def test_ci_refuses_debt(repo, ledger, items, error, monkeypatch, capsys):
    root, base = repo
    (root / DEBT).write_text(ledger, encoding="utf-8")
    observed(root, *items)
    monkeypatch.chdir(root)
    monkeypatch.setattr(sys, "argv", ["check_debt.py", "--base", base])
    assert main() == 1
    assert error in capsys.readouterr().err


def test_one_smaller_residual_can_move_to_a_new_package_leaf(repo):
    root, base = repo
    (root / DEBT).write_text(row("a/b.py", 10, "a.py"), encoding="utf-8")
    observed(root, size("a/b.py", 310))
    verify(root, base)
    git("add", str(DEBT), cwd=root)
    commit(root, "split")
    verify(root, git("rev-parse", "HEAD", cwd=root))


def test_unavailable_base_fails_closed(repo):
    root, _ = repo
    observed(root, size())
    with pytest.raises(RuntimeError, match="git"):
        verify(root, "a" * 40)


def test_web_finding_cannot_replace_a_python_finding_at_the_same_total(repo):
    root, base = repo
    (root / DEBT).write_text(row("web/src/a.ts"), encoding="utf-8")
    observed(root)
    (root / "reports/architecture-web.json").write_text(
        json.dumps({"diagnostics": [size("web/src/a.ts")]}), encoding="utf-8"
    )
    verify(root, None)
    with pytest.raises(ValueError, match="new debt"):
        verify(root, base)


def test_same_symbol_on_two_lines_costs_two_and_line_numbers_can_move(repo):
    root, base = repo
    first = {"path": "a.py", "line": 3, "symbol": "_helper", "rule": "class-helper", "value": 1}
    observed(root, first, dict(first, line=4))
    (root / DEBT).write_text("a.py\tclass-helper\t_helper\t2\n", encoding="utf-8")
    verify(root, None)
    with pytest.raises(ValueError, match="new debt"):
        verify(root, base)
    observed(root, dict(first, line=5))
    with pytest.raises(ValueError, match="stale"):
        verify(root, None)


def test_the_base_must_have_a_ledger_even_when_everything_is_clean(repo):
    root, _ = repo
    git("rm", "--cached", str(DEBT), cwd=root)
    commit(root, "drop")
    (root / DEBT).write_text("", encoding="utf-8")
    observed(root)
    with pytest.raises(RuntimeError, match="git show"):
        verify(root, git("rev-parse", "HEAD", cwd=root))


def test_required_python_check_needs_unsharded_debt_check():
    root = Path(__file__).resolve().parents[4]
    ci = yaml.safe_load((root / ".github/workflows/ci.yml").read_text(encoding="utf-8"))
    assert "develop" in ci[True]["push"]["branches"]
    jobs = ci["jobs"]
    assert "architecture" in jobs["python"]["needs"]
    job = jobs["architecture"]
    assert "strategy" not in job
    assert "if" not in job
    checkout = next(
        step for step in job["steps"] if step.get("uses", "").startswith("actions/checkout@")
    )
    assert checkout["with"]["fetch-depth"] == 0
    step = next(step for step in job["steps"] if "check_debt.py" in step.get("run", ""))
    assert "github.event.pull_request.base.sha" in step["env"]["BASE_SHA"]
    assert "github.event.before" in step["env"]["BASE_SHA"]
    assert "--base" in step["run"]
    assert "if" not in step
    assert "PYTHONPATH" not in step["env"]


def test_pre_gate_release_checks_the_snapshot_without_inventing_a_base(repo):
    root, _ = repo
    git("rm", "--cached", str(DEBT), str(DEBT.with_name("check_debt.py")), cwd=root)
    commit(root, "before the checker")
    base = git("rev-parse", "HEAD", cwd=root)
    observed(root, size())
    verify(root, base)
    observed(root)
    with pytest.raises(ValueError, match="stale"):
        verify(root, base)


def test_paying_down_all_debt_removes_every_allowance(repo):
    root, base = repo
    (root / DEBT).write_text("", encoding="utf-8")
    observed(root)
    verify(root, base)
    git("add", str(DEBT), cwd=root)
    commit(root, "clean")
    observed(root, size())
    (root / DEBT).write_text(row(), encoding="utf-8")
    with pytest.raises(ValueError, match="new debt"):
        verify(root, git("rev-parse", "HEAD", cwd=root))


def test_only_the_bundled_web_directory_is_ignored(tmp_path):
    packages = tmp_path / "packages"
    for folder in ("exactdocs/_web", "exactdocs/search/_web"):
        source = packages / "exactdocs/src" / folder / "huge.py"
        source.parent.mkdir(parents=True)
        source.write_text("# line\n" * 500, encoding="utf-8")
    findings = analyze(read_sources(packages)).diagnostics
    assert [(v.rule, v.value, v.path) for v in findings] == [
        ("module-size", 500, "packages/exactdocs/src/exactdocs/search/_web/huge.py")
    ]


def test_limits_and_generated_files_need_explicit_review():
    assert constants.PINNED_DEBT_LIMITS["module-size"] == constants.MAX_LINES
    assert constants.DEBT_LIMITS == constants.PINNED_DEBT_LIMITS
    policy = constants.PACKAGES.parent / "web/scripts/constants.json"
    config = json.loads(policy.read_text(encoding="utf-8"))
    assert config["setupFiles"] == ["src/test/setup.ts"]
    assert set(config["generated"]) == {
        "src/routeTree.gen.ts",
        "src/shared/lib/api-schema.d.ts",
    }


def test_raising_the_ceiling_fails_even_with_a_regenerated_ledger(repo, monkeypatch):
    root, base = repo
    monkeypatch.setattr(constants, "MAX_LINES", 2000)
    (root / DEBT).write_text("", encoding="utf-8")
    observed(root)
    with pytest.raises(ValueError, match="300"):
        verify(root, base)


@pytest.mark.parametrize("name", ["Reader.load", "Different.load"])
def test_one_off_transfer_requires_the_same_qualified_symbol(repo, name):
    root, _ = repo
    (root / DEBT).write_text("a.py\tclass-helper\tReader.load\t1\n", encoding="utf-8")
    git("add", str(DEBT), cwd=root)
    commit(root, "class helper")
    base = git("rev-parse", "HEAD", cwd=root)
    (root / DEBT).write_text(f"a/b.py\tclass-helper\t{name}\t1\ta.py\n", encoding="utf-8")
    observed(
        root, {"path": "a/b.py", "rule": "class-helper", "symbol": name, "value": 1, "line": 2}
    )
    if name == "Reader.load":
        verify(root, base)
    else:
        with pytest.raises(ValueError, match="source"):
            verify(root, base)
