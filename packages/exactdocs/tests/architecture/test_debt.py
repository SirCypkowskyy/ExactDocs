"""Exercise the same comparison CI uses against an immutable Git tree."""

import json
import sys
from pathlib import Path

import pytest
import yaml

import check_debt
from archcheck import constants, read_sources
from archcheck.constants import (
    ADOPTABLE_RULES,
    ADOPTED,
    CHECKED_BRANCH,
    CHECKER,
    DEBT_OWNERS,
    DEBT_SHARDS,
    WEB_ADOPTABLE_RULES,
    WEB_ADOPTED,
)
from archcheck.debt import join, parse_ledger
from archcheck.report import analyze
from check_debt import main, verify
from debt_repo import CATALOG, commit, lines, observed, record, row, size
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


def renamed(root, target, source="a.py"):
    """Give the source content Git can pair, commit that as the base, then stage the move."""
    (root / CATALOG / source).write_text(lines(320))
    base = commit(root, "content")
    (root / CATALOG / target).parent.mkdir(parents=True, exist_ok=True)
    git("mv", f"{CATALOG}{source}", f"{CATALOG}{target}", cwd=root)
    return base


def test_a_renamed_module_keeps_its_allowance_without_naming_its_old_path(repo):
    root, _ = repo
    base = renamed(root, "other/a.py")
    record(root, row("other/a.py"))
    observed(root, size("other/a.py"))
    verify(root, base)
    verify(root, commit(root, "moved"))


def test_a_renamed_module_cannot_grow(repo):
    root, _ = repo
    base = renamed(root, "other/a.py")
    record(root, row("other/a.py", 21))
    observed(root, size("other/a.py", 321))
    with pytest.raises(ValueError, match="debt grew"):
        verify(root, base)


def test_a_deleted_module_gives_its_allowance_to_no_unrelated_file(repo):
    """Git pairs files by content. Naming the deleted path in column five proves nothing."""
    root, base = repo
    (root / CATALOG / "a.py").unlink()
    new = f"{DEBT_OWNERS['retrieval']}brand_new_giant.py"
    record(root, retrieval=f"{new}\tmodule-size\tlines\t20\t{CATALOG}a.py\n")
    observed(root, size("brand_new_giant.py", at=DEBT_OWNERS["retrieval"]))
    with pytest.raises(ValueError, match="invalid transfer"):
        verify(root, base)


def test_the_rows_of_a_renamed_module_cannot_go_to_two_files(repo):
    root, _ = repo
    helper = dict(size(), rule="class-helper", symbol="_helper", value=1)
    record(root, f"{CATALOG}a.py\tclass-helper\t_helper\t1\n" + row())
    base = renamed(root, "x/p.py")
    there = f"{CATALOG}y/q.py"
    record(root, row("x/p.py") + f"{there}\tclass-helper\t_helper\t1\t{CATALOG}a.py\n")
    observed(root, size("x/p.py"), dict(helper, path=there))
    with pytest.raises(ValueError, match="no source with this rule and symbol"):
        verify(root, base)


def test_a_directory_allowance_stays_behind_when_only_its_init_moves(repo):
    """Git pairs ``__init__.py`` files on a docstring. The row counts the directory's modules."""
    root, _ = repo
    init = f"{CATALOG}wide/__init__.py"
    (root / CATALOG / "wide").mkdir()
    (root / init).write_text('"""Twelve modules side by side."""\n')
    record(root, row() + f"{init}\tpackage-width\tmodules\t3\n")
    base = commit(root, "a crowded package")
    (root / CATALOG / "fresh").mkdir()
    there = f"{CATALOG}fresh/__init__.py"
    git("mv", init, there, cwd=root)
    record(root, row() + f"{there}\tpackage-width\tmodules\t3\n")
    wide = dict(size("fresh/__init__.py"), rule="package-width", symbol="modules", value=12)
    observed(root, size(), wide)
    with pytest.raises(ValueError, match="new debt"):
        verify(root, base)


def test_the_split_of_step_3_passes_when_git_pairs_the_old_module_with_a_leaf(repo):
    root, _ = repo
    (root / CATALOG / "a.py").write_text(lines(450))
    record(root, f"{CATALOG}a.py\tclass-helper\tReader.load\t1\n" + row(excess=150))
    base = commit(root, "450 lines and one helper")
    (root / CATALOG / "a").mkdir(exist_ok=True)
    git("mv", f"{CATALOG}a.py", f"{CATALOG}a/_legacy.py", cwd=root)
    (root / CATALOG / "a/_legacy.py").write_text(lines(380))
    helper = dict(size("a/reader.py"), rule="class-helper", symbol="Reader.load", value=1)
    record(
        root,
        row("a/_legacy.py", 80, "a.py")
        + f"{CATALOG}a/reader.py\tclass-helper\tReader.load\t1\t{CATALOG}a.py\n",
    )
    observed(root, size("a/_legacy.py", 380), helper)
    verify(root, base)


def paid_down_after_a_move(root):
    """Two checked changes on the protected branch: move ``a.py``, then cut it to 400 lines."""
    (root / CATALOG / "a.py").write_text(lines(1000))
    record(root, row(excess=700))
    main = commit(root, "main")
    (root / CATALOG / "other").mkdir()
    git("mv", f"{CATALOG}a.py", f"{CATALOG}other/a.py", cwd=root)
    record(root, row("other/a.py", 700))
    observed(root, size("other/a.py", 1000))
    verify(root, main)
    moved = commit(root, "first change: move")
    (root / CATALOG / "other/a.py").write_text(lines(400))
    record(root, row("other/a.py", 100))
    observed(root, size("other/a.py", 400))
    verify(root, moved)
    checked = commit(root, "second change: pay down 600 lines")
    git("update-ref", f"refs/remotes/{CHECKED_BRANCH}", checked, cwd=root)
    return main


def test_a_move_and_a_later_paydown_pass_against_the_older_base(repo):
    """One diff from the older base no longer pairs the files. The two changes do."""
    root, _ = repo
    verify(root, paid_down_after_a_move(root))


def test_a_move_and_a_later_paydown_pass_in_the_release_merge(repo):
    """The release: CI checks the merge of the protected branch into the older base."""
    root, _ = repo
    main = paid_down_after_a_move(root)
    branch = git("rev-parse", "HEAD", cwd=root)
    git("checkout", "--quiet", "--detach", main, cwd=root)
    identity = ("-c", "user.name=Test", "-c", "user.email=test@example.com")
    git(*identity, "merge", "--no-ff", "-m", "merge", branch, cwd=root)
    observed(root, size("other/a.py", 400))
    verify(root, main)


def walked(root, *, recreate=False):
    """A branch nobody checked commit by commit: move the module, then replace all of it."""
    there = DEBT_OWNERS["retrieval"]
    (root / CATALOG / "a.py").write_text(lines(1000))
    record(root, row(excess=700))
    base = commit(root, "base")
    (root / there).mkdir(parents=True)
    git("mv", f"{CATALOG}a.py", f"{there}giant.py", cwd=root)
    record(root, retrieval=row("giant.py", 700, at=there))
    commit(root, "branch commit 1: move")
    if recreate:
        git("rm", "--quiet", f"{there}giant.py", cwd=root)
        commit(root, "branch commit 2: delete")
        (root / there).mkdir(parents=True)
    (root / there / "giant.py").write_text("".join(f"unrelated_{n} = {n}\n" for n in range(1000)))
    commit(root, "last branch commit: all new code under the old allowance")
    observed(root, size("giant.py", 1000, at=there))
    return base


@pytest.mark.parametrize("recreate", [False, True])
def test_commits_of_one_branch_cannot_walk_an_allowance_to_unrelated_code(repo, recreate):
    root, _ = repo
    with pytest.raises(ValueError, match="new debt"):
        verify(root, walked(root, recreate=recreate))


def test_commits_of_one_branch_cannot_walk_an_allowance_in_the_merge_ci_tests(repo):
    root, _ = repo
    base = walked(root)
    branch = git("rev-parse", "HEAD", cwd=root)
    git("update-ref", f"refs/remotes/{CHECKED_BRANCH}", base, cwd=root)
    git("checkout", "--quiet", "--detach", base, cwd=root)
    identity = ("-c", "user.name=Test", "-c", "user.email=test@example.com")
    git(*identity, "merge", "--no-ff", "-m", "merge", branch, cwd=root)
    with pytest.raises(ValueError, match="new debt"):
        verify(root, base)


def test_commits_of_a_side_branch_merged_into_the_checked_branch_are_not_chained(repo):
    """#924: the checked branch took a true merge, and the change forked from its side branch.

    Only first-parent commits of the checked branch passed the check, so the side branch's
    move and rewrite are judged as one diff, like any unchecked commits.
    """
    root, _ = repo
    base = walked(root)
    side = git("rev-parse", "HEAD", cwd=root)
    git("checkout", "--quiet", "--detach", base, cwd=root)
    identity = ("-c", "user.name=Test", "-c", "user.email=test@example.com")
    git(*identity, "merge", "--no-ff", "-m", "merge the side branch", side, cwd=root)
    git("update-ref", f"refs/remotes/{CHECKED_BRANCH}", "HEAD", cwd=root)
    git("checkout", "--quiet", "--detach", side, cwd=root)
    with pytest.raises(ValueError, match="new debt"):
        verify(root, base)


def test_a_whole_module_moved_into_its_own_package_keeps_its_rows(repo):
    root, _ = repo
    (root / CATALOG / "a.py").write_text(lines(320))
    base = commit(root, "320 lines")
    git("mv", f"{CATALOG}a.py", f"{CATALOG}a/main.py", cwd=root)
    record(root, row("a/main.py"))
    observed(root, size("a/main.py"))
    verify(root, base)


def test_a_module_moved_into_its_own_package_in_two_hops_is_read_the_same(repo):
    """One hop or two, the ledger decides: no fifth field is a rename, one makes it a split."""
    root, _ = repo
    (root / CATALOG / "a.py").write_text(lines(320))
    base = commit(root, "320 lines")
    git("mv", f"{CATALOG}a.py", f"{CATALOG}tmp.py", cwd=root)
    commit(root, "first hop")
    git("mv", f"{CATALOG}tmp.py", f"{CATALOG}a/main.py", cwd=root)
    commit(root, "second hop")
    observed(root, size("a/main.py"))
    record(root, row("a/main.py"))
    verify(root, base)
    record(root, row("a/main.py", 20, "a.py"))
    with pytest.raises(ValueError, match="numeric excess must shrink"):
        verify(root, base)


def test_a_move_that_is_not_staged_is_refused_with_a_hint(repo):
    root, base = repo
    (root / CATALOG / "other").mkdir()
    (root / CATALOG / "a.py").rename(root / CATALOG / "other/a.py")
    record(root, row("other/a.py"))
    observed(root, size("other/a.py"))
    with pytest.raises(ValueError, match=r"(?s)new debt.*stage the move"):
        verify(root, base)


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
    assert config["limits"]["MAX_MODULES"] == constants.PINNED_DEBT_LIMITS["package-width"]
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


TUPLES = ADOPTED / "builder-tuple.tsv"
"""The list #869 reviewed. Main has it since v0.15.0, so it is gone; these tests keep the rule
adoptable, as it was until then, to exercise a list a base lacks."""
LISTED = [f"{CATALOG}a.py\tbuilder-tuple\t{name}\t1\n" for name in ("extra", "other", "wire")]
"""Three tuple rows; the base's list holds the last two."""
WIRE = dict(size(), rule="builder-tuple", symbol="wire", value=1)
OTHER, EXTRA = dict(WIRE, symbol="other"), dict(WIRE, symbol="extra")


@pytest.fixture
def adoptable(repo, monkeypatch):
    """The base predates the tuple rule, and the rule may have a list."""
    monkeypatch.setattr(check_debt, "ADOPTABLE_RULES", ADOPTABLE_RULES | {"builder-tuple"})
    return repo


@pytest.fixture
def listed(adoptable):
    """Two tuple rows in the ledger, both in the reviewed list the change adds."""
    root, base = adoptable
    record(root, "".join(LISTED[1:]) + row())
    observed(root, WIRE, OTHER, size())
    (root / ADOPTED).mkdir()
    (root / TUPLES).write_text("".join(LISTED[1:]), encoding="utf-8")
    return root, base


def test_without_its_list_a_new_rule_s_rows_are_new_debt(adoptable):
    root, base = adoptable
    record(root, "".join(LISTED[1:]) + row())
    observed(root, WIRE, OTHER, size())
    with pytest.raises(ValueError, match="new debt"):
        verify(root, base)


def test_the_list_admits_its_rows_and_prints_them(listed, capsys):
    root, base = listed
    verify(root, base)
    assert "+" + LISTED[2] in capsys.readouterr().out


def test_the_list_admits_any_part_of_itself(listed):
    root, base = listed
    record(root, LISTED[2] + row())
    observed(root, WIRE, size())
    verify(root, base)


@pytest.mark.parametrize(
    ("ledger", "items", "error"),
    [
        ("".join(LISTED) + row(), [WIRE, OTHER, EXTRA, size()], "new debt"),
        (LISTED[2].replace("\t1\n", "\t2\n") + row(), [WIRE, WIRE, size()], "debt grew"),
        (LISTED[2] + row(excess=21), [WIRE, size(lines=321)], "debt grew"),
    ],
)
def test_the_list_admits_nothing_beyond_itself(listed, ledger: str, items, error: str):
    root, base = listed
    record(root, ledger)
    observed(root, *items)
    with pytest.raises(ValueError, match=error):
        verify(root, base)


def test_a_list_holds_only_rows_of_its_own_rule(listed):
    root, base = listed
    (root / TUPLES).write_text(row(), encoding="utf-8")
    with pytest.raises(ValueError, match="lists only builder-tuple rows"):
        verify(root, base)


def test_a_list_for_a_rule_the_base_already_enforces_admits_nothing(repo):
    """The forged ``adopted/module-size.tsv`` of the review of #901."""
    root, base = repo
    grown = row(excess=21) + row("b.py", 109)
    record(root, grown)
    observed(root, size(lines=321), size("b.py", 409))
    with pytest.raises(ValueError, match="debt grew"):
        verify(root, base)
    (root / ADOPTED).mkdir()
    forged = root / ADOPTED / "module-size.tsv"
    forged.write_text(grown, encoding="utf-8")
    with pytest.raises(ValueError, match="already enforces"):
        verify(root, base)
    forged.unlink()
    record(root, f"{CATALOG}a.py\tclass-helper\tReader.load\t1\n" + row())
    observed(root, size(), dict(size(), rule="class-helper", symbol="Reader.load", value=1))
    (root / ADOPTED / "class-helper.tsv").write_text(
        f"{CATALOG}a.py\tclass-helper\tReader.load\t1\n", encoding="utf-8"
    )
    with pytest.raises(ValueError, match="already enforces"):
        verify(root, base)


def test_a_new_rule_admits_its_listed_rows_and_nothing_wider(repo):
    root, base = repo
    init = "__init__.py"
    listed = f"{CATALOG}{init}\tpackage-width\tmodules\t3\n"
    wide = dict(size(init), rule="package-width", symbol="modules")
    record(root, listed + row())
    observed(root, dict(wide, value=12), size())
    with pytest.raises(ValueError, match="new debt"):
        verify(root, base)
    (root / ADOPTED).mkdir()
    (root / ADOPTED / "package-width.tsv").write_text(listed, encoding="utf-8")
    verify(root, base)
    record(root, listed.replace("\t3\n", "\t4\n") + row())
    observed(root, dict(wide, value=13), size())
    with pytest.raises(ValueError, match="debt grew"):
        verify(root, base)
    other = f"{CATALOG}x/{init}\tpackage-width\tmodules\t1\n"
    record(root, listed + row() + other)
    observed(root, dict(wide, value=12), size(), dict(wide, path=f"{CATALOG}x/{init}", value=10))
    with pytest.raises(ValueError, match="new debt"):
        verify(root, base)
    (root / ADOPTED / "package-width.tsv").unlink()
    base = commit(root, "the base records the rule and its list is gone")
    (root / ADOPTED / "package-width.tsv").write_text(listed + other, encoding="utf-8")
    with pytest.raises(ValueError, match="already enforces"):
        verify(root, base)


def test_a_base_with_the_reviewed_list_ratchets_tuples_whatever_file_implements_the_rule(adoptable):
    root, _ = adoptable
    reviewed = root / TUPLES
    reviewed.parent.mkdir()
    reviewed.write_text(original := f"{CATALOG}a.py\tbuilder-tuple\twire\t1\n", encoding="utf-8")
    observed(root, size())
    clean = commit(root, "the list is in the base and every tuple is paid")
    record(root, original + row())
    observed(root, dict(size(), rule="builder-tuple", symbol="wire", value=1), size())
    with pytest.raises(ValueError, match="new debt"):
        verify(root, clean)


def test_the_release_onto_a_base_without_a_new_rule_admits_the_committed_ledger():
    """Keeps a paydown or a split from blocking develop into main. Delete each list after it."""
    root = constants.PACKAGES.parent
    shards = {
        file.name: file.read_text(encoding="utf-8") for file in (root / DEBT_SHARDS).iterdir()
    }
    recorded, origins = join(shards)
    lists = sorted((root / ADOPTED).glob("*.tsv"))
    assert lists
    web = DEBT_OWNERS["web"]
    for file in [*lists, *sorted((root / WEB_ADOPTED).glob("*.tsv"))]:
        reviewed, _ = parse_ledger(file.read_text(encoding="utf-8"))
        # A rule adopted for the web separately has its web rows in ``adopted/web/`` only.
        scoped = file.stem in WEB_ADOPTABLE_RULES
        on_web = file.parent == root / WEB_ADOPTED
        rows = {
            key: value
            for key, value in recorded.items()
            if key[1] == file.stem and not (scoped and key[0].startswith(web) != on_web)
        }
        for (path, rule, symbol), value in rows.items():
            listed = origins.get((path, rule, symbol), path), rule, symbol
            assert value <= reviewed.get(listed, 0), listed
