"""Exercise the same comparison CI uses against an immutable Git tree."""

import json
import sys
from pathlib import Path

import pytest
import yaml

from archcheck import constants, read_sources
from archcheck.constants import ADOPTED, CHECKER, DEBT_SHARDS
from archcheck.debt import parse_ledger
from archcheck.report import analyze
from archcheck.shards import join
from check_debt import main, verify
from debt_repo import CATALOG, commit, observed, record, row, size
from fixture_repo import git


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
    record(root, ledger)
    observed(root, *items)
    monkeypatch.chdir(root)
    monkeypatch.setattr(sys, "argv", ["check_debt.py", "--base", base])
    assert main() == 1
    assert error in capsys.readouterr().err


def test_one_smaller_residual_can_move_to_a_new_package_leaf(repo):
    root, base = repo
    record(root, row("a/b.py", 10, "a.py"))
    observed(root, size("a/b.py", 310))
    verify(root, base)
    verify(root, commit(root, "split"))


def test_unavailable_base_fails_closed(repo):
    root, _ = repo
    observed(root, size())
    with pytest.raises(RuntimeError, match="git"):
        verify(root, "a" * 40)


def test_web_finding_cannot_replace_a_python_finding_at_the_same_total(repo):
    root, base = repo
    record(root, web=row("src/a.ts", at="web/"))
    observed(root, web=[size("src/a.ts", at="web/")])
    verify(root, None)
    with pytest.raises(ValueError, match="new debt"):
        verify(root, base)


def test_same_symbol_on_two_lines_costs_two_and_line_numbers_can_move(repo):
    root, base = repo
    first = dict(size(), line=3, symbol="_helper", rule="class-helper", value=1)
    observed(root, first, dict(first, line=4))
    record(root, f"{CATALOG}a.py\tclass-helper\t_helper\t2\n")
    verify(root, None)
    with pytest.raises(ValueError, match="new debt"):
        verify(root, base)
    observed(root, dict(first, line=5))
    with pytest.raises(ValueError, match="stale"):
        verify(root, None)


def test_the_base_must_have_a_ledger_even_when_everything_is_clean(repo):
    root, _ = repo
    git("rm", "-r", "--cached", str(DEBT_SHARDS), cwd=root)
    base = commit(root, "drop", stage=False)
    record(root, "")
    observed(root)
    with pytest.raises(ValueError, match="missing debt shard"):
        verify(root, base)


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
    git("rm", "-r", "--cached", str(DEBT_SHARDS), str(CHECKER), cwd=root)
    base = commit(root, "before the checker", stage=False)
    observed(root, size())
    verify(root, base)
    observed(root)
    with pytest.raises(ValueError, match="stale"):
        verify(root, base)


def test_paying_down_all_debt_removes_every_allowance(repo):
    root, base = repo
    record(root, "")
    observed(root)
    verify(root, base)
    clean = commit(root, "clean")
    observed(root, size())
    record(root, row())
    with pytest.raises(ValueError, match="new debt"):
        verify(root, clean)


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
    record(root, "")
    observed(root)
    with pytest.raises(ValueError, match="300"):
        verify(root, base)


@pytest.mark.parametrize("name", ["Reader.load", "Different.load"])
def test_one_off_transfer_requires_the_same_qualified_symbol(repo, name):
    root, _ = repo
    record(root, f"{CATALOG}a.py\tclass-helper\tReader.load\t1\n")
    base = commit(root, "class helper")
    record(root, f"{CATALOG}a/b.py\tclass-helper\t{name}\t1\t{CATALOG}a.py\n")
    observed(root, dict(size("a/b.py"), rule="class-helper", symbol=name, value=1, line=2))
    if name == "Reader.load":
        verify(root, base)
    else:
        with pytest.raises(ValueError, match="source"):
            verify(root, base)


RULES = pytest.mark.parametrize(("rule", "value"), [("builder-tuple", 1), ("builder-origins", 16)])
"""One finding of each adopted rule that owes 1: an occurrence, and one origin over the limit."""


@RULES
def test_a_base_without_a_rule_admits_any_part_of_its_reviewed_list(repo, capsys, rule, value):
    root, base = repo
    wire = dict(size(), rule=rule, symbol="wire", value=value)
    other, extra = dict(wire, symbol="other"), dict(wire, symbol="extra")
    listed = [f"{CATALOG}a.py\t{rule}\t{name}\t1\n" for name in ("extra", "other", "wire")]
    record(root, "".join(sorted([*listed[1:], row()])))
    observed(root, wire, other, size())
    with pytest.raises(ValueError, match="new debt"):
        verify(root, base)
    reviewed = root / ADOPTED / f"{rule}.tsv"
    reviewed.parent.mkdir()
    reviewed.write_text("".join(listed[1:]), encoding="utf-8")
    verify(root, base)
    assert "+" + listed[2] in capsys.readouterr().out
    record(root, "".join(sorted([listed[2], row()])))
    observed(root, wire, size())
    verify(root, base)
    for rows, items, error in (
        ([*listed, row()], [wire, other, extra, size()], "new debt"),
        ([listed[2].replace("\t1\n", "\t2\n"), row()], [wire, wire, size()], "debt grew"),
        ([listed[2], row(excess=21)], [wire, size(lines=321)], "debt grew"),
    ):
        record(root, "".join(sorted(rows)))
        observed(root, *items)
        with pytest.raises(ValueError, match=error):
            verify(root, base)
    reviewed.write_text(row(), encoding="utf-8")
    with pytest.raises(ValueError, match=f"lists only {rule} rows"):
        verify(root, base)
    reviewed.rename(reviewed.with_name("module-size.tsv"))
    with pytest.raises(ValueError, match="unexpected reviewed list"):
        verify(root, base)


@RULES
def test_a_base_with_the_reviewed_list_ratchets_whatever_file_implements_the_rule(
    repo, rule, value
):
    root, _ = repo
    reviewed = root / ADOPTED / f"{rule}.tsv"
    reviewed.parent.mkdir()
    reviewed.write_text(original := f"{CATALOG}a.py\t{rule}\twire\t1\n", encoding="utf-8")
    observed(root, size())
    clean = commit(root, "the list is in the base and every finding is paid")
    record(root, "".join(sorted([original, row()])))
    observed(root, dict(size(), rule=rule, symbol="wire", value=value), size())
    with pytest.raises(ValueError, match="new debt"):
        verify(root, clean)


def test_a_list_added_next_to_one_in_the_base_adopts_only_its_own_rule(repo):
    root, _ = repo
    (root / ADOPTED).mkdir()
    tuples = f"{CATALOG}a.py\tbuilder-tuple\twire\t1\n"
    (root / ADOPTED / "builder-tuple.tsv").write_text(tuples, encoding="utf-8")
    base = commit(root, "the tuple list is in the base and every tuple is paid")
    origins = f"{CATALOG}a.py\tbuilder-origins\twire\t1\n"
    (root / ADOPTED / "builder-origins.tsv").write_text(origins, encoding="utf-8")
    wire = dict(size(), rule="builder-origins", symbol="wire", value=16)
    record(root, origins + row())
    observed(root, wire, size())
    verify(root, base)
    record(root, origins + tuples + row())
    observed(root, wire, dict(wire, rule="builder-tuple", value=1), size())
    with pytest.raises(ValueError, match=r"new debt.*builder-tuple"):
        verify(root, base)


def test_a_reviewed_count_replaces_the_one_a_base_recorded_before_the_rule_widened(repo):
    root, _ = repo
    record(root, f"{CATALOG}a.py\tbuilder-origins\twire\t1\n" + row())
    base = commit(root, "one direct origin over the limit")
    wide = f"{CATALOG}a.py\tbuilder-origins\twire\t3\n"
    record(root, wide + row())
    observed(root, dict(size(), rule="builder-origins", symbol="wire", value=18), size())
    with pytest.raises(ValueError, match="debt grew"):
        verify(root, base)
    (root / ADOPTED).mkdir()
    (root / ADOPTED / "builder-origins.tsv").write_text(wide, encoding="utf-8")
    verify(root, base)


@pytest.mark.parametrize("rule", ["builder-tuple", "builder-origins"])
def test_the_release_onto_a_base_without_a_rule_admits_the_committed_ledger(rule):
    """Keeps a paydown or a split from blocking develop into main. Delete it with the list."""
    root = constants.PACKAGES.parent
    reviewed, _ = parse_ledger((root / ADOPTED / f"{rule}.tsv").read_text(encoding="utf-8"))
    shards = {
        file.name: file.read_text(encoding="utf-8") for file in (root / DEBT_SHARDS).iterdir()
    }
    recorded, origins = join(shards)
    rows = {key: value for key, value in recorded.items() if key[1] == rule}
    assert rows
    for (path, _, symbol), value in rows.items():
        listed = origins.get((path, rule, symbol), path), rule, symbol
        assert value <= reviewed.get(listed, 0), listed
