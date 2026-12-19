"""A changed checker admits what it finds in the base tree beyond the base's own checker (#932).

Each base here holds a real copy of the checker, so both checkers run on the base tree. The
base's copy is blind to ``single-importer`` unless a test says otherwise. In the base tree
``f`` in ``x.py`` has one importer, ``y.py``, and the base ledger has no row for it.
"""

import shutil
from pathlib import Path

import pytest

from archcheck.constants import ADOPTED, STORED_TYPES
from check_debt import verify
from debt_remeasure import ARCHCHECK, REPORT
from debt_repo import CATALOG, commit, observed, record, row, size
from fixture_repo import git

HERE = Path(__file__).parent
EXPOSURE = ARCHCHECK / "dependencies" / "_exposure.py"
CONTRACTS = STORED_TYPES.relative_to(HERE.parents[3]) / "jobs-1-types.txt"
LONE = f"{CATALOG}x.py\tsingle-importer\tf\t1\n"
OTHER = f"{CATALOG}y.py\tsingle-importer\tg\t1\n"
F = dict(size("x.py", 301), rule="single-importer", symbol="f", value=1)
REAL = (HERE / "archcheck/dependencies/_exposure.py").read_text(encoding="utf-8")
BLIND = REAL.replace("if len(users) == 1 and", "if len(users) == -1 and")
assert BLIND != REAL


def base(root, *, blind=True, ledger=OTHER, contract="", holder="x.py"):
    """Commit a base: the checker, ``f`` in ``holder``, its importer and no row for ``f``."""
    shutil.copytree(
        HERE / "archcheck", root / ARCHCHECK, ignore=shutil.ignore_patterns("__pycache__")
    )
    shutil.copy2(HERE / "report_modules.py", root / REPORT)
    (root / EXPOSURE).write_text(BLIND if blind else REAL, encoding="utf-8")
    (root / "web/scripts").mkdir(parents=True)
    shutil.copy2(HERE.parents[3] / "web/scripts/constants.json", root / "web/scripts")
    (root / CONTRACTS).parent.mkdir(parents=True)
    (root / CONTRACTS).write_text(contract, encoding="utf-8")
    kernel = root / "packages/exactdocs-kernel/src/exactdocs_kernel/__init__.py"
    kernel.parent.mkdir(parents=True)
    kernel.write_text('"""Kernel."""\n', encoding="utf-8")
    (root / CATALOG / holder).write_text("def f(): ...\n", encoding="utf-8")
    module = holder.removesuffix(".py").replace("/", ".")
    use = f"from exactdocs.catalog.{module} import f\nf()\n"
    (root / CATALOG / "y.py").write_text(use, encoding="utf-8")
    (root / ADOPTED).mkdir()
    (root / ADOPTED / "single-importer.tsv").write_text("", encoding="utf-8")
    record(root, row() + ledger)
    observed(root, size())
    return commit(root, "the base")


def admit_f(root, *, at="x.py"):
    """The change records ``f`` in the ledger and in the list, where the head reports it."""
    lone = LONE.replace("x.py", at)
    record(root, row() + lone)
    (root / ADOPTED / "single-importer.tsv").write_text(lone, encoding="utf-8")
    observed(root, size(), dict(F, path=f"{CATALOG}{at}"))


@pytest.mark.parametrize("ledger", [OTHER, ""], ids=["rule-in-ledger", "rule-paid-in-ledger"])
def test_a_checker_that_finds_more_admits_it_to_the_ledger_and_the_list(
    repo, ledger, capsys, tmp_path, monkeypatch
):
    root, _ = repo
    sha = base(root, ledger=ledger)
    admit_f(root)
    with pytest.raises(ValueError, match=r"raises|new debt"):
        verify(root, sha)
    summary = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    (root / EXPOSURE).write_text(REAL, encoding="utf-8")
    verify(root, sha)
    assert "finds 1 rows in the base tree" in capsys.readouterr().out
    assert LONE in summary.read_text(encoding="utf-8")


def test_an_admitted_row_follows_its_module_and_admits_nothing_else(repo):
    root, _ = repo
    sha = base(root)
    (root / EXPOSURE).write_text(REAL, encoding="utf-8")
    git("mv", f"{CATALOG}x.py", f"{CATALOG}z.py", cwd=root)
    (root / CATALOG / "y.py").write_text(
        "from exactdocs.catalog.z import f\nf()\n", encoding="utf-8"
    )
    admit_f(root, at="z.py")
    verify(root, sha)
    moved = LONE.replace("x.py", "z.py")
    record(root, row() + moved + moved.replace("\tf\t", "\th\t"))
    (root / ADOPTED / "single-importer.tsv").write_text("", encoding="utf-8")
    observed(
        root, size(), dict(F, path=f"{CATALOG}z.py"), dict(F, path=f"{CATALOG}z.py", symbol="h")
    )
    with pytest.raises(ValueError, match=r"raises|new debt"):
        verify(root, sha)


@pytest.mark.parametrize("edit", ["", "rule", "debt"])
def test_drift_on_develop_stays_new_debt_whatever_the_checker_edit(repo, edit):
    """Both checkers report ``f``. Two merged changes left it out of the base ledger."""
    root, _ = repo
    sha = base(root, blind=False)
    if edit:
        file = root / ARCHCHECK / ("debt.py" if edit == "debt" else "rules.py")
        file.write_text(file.read_text(encoding="utf-8") + "# reworded\n", encoding="utf-8")
    admit_f(root)
    with pytest.raises(ValueError, match=r"raises|new debt"):
        verify(root, sha)


def test_a_contract_dropped_in_the_head_is_not_base_debt(repo):
    """The base tree's step type list exempts ``f``. Both checkers read that list."""
    root, _ = repo
    sha = base(root, contract="exactdocs.catalog.x.f\n")
    (root / CONTRACTS).write_text("", encoding="utf-8")
    (root / EXPOSURE).write_text(REAL, encoding="utf-8")
    admit_f(root)
    with pytest.raises(ValueError, match=r"raises|new debt"):
        verify(root, sha)


def test_a_base_that_cannot_be_measured_fails_naming_it(repo):
    root, _ = repo
    sha = base(root)
    git("rm", "-q", "web/scripts/constants.json", cwd=root)
    sha = commit(root, "a base without the limits file")
    (root / EXPOSURE).write_text(REAL, encoding="utf-8")
    admit_f(root)
    with pytest.raises(ValueError, match=f"base at {sha}"):
        verify(root, sha)


def test_a_row_admitted_on_a_leftover_gets_no_fifth_field_range(repo):
    """``a.py`` is gone and ``a/_unsplit.py`` holds ``f``. An admitted row names no origin, so
    like any row without the field it cannot move to a sibling (#961)."""
    root, _ = repo
    (root / CATALOG / "a.py").unlink()
    sha = base(root, holder="a/_unsplit.py")
    git("rm", "-q", f"{CATALOG}a/_unsplit.py", cwd=root)
    (root / CATALOG / "a/_reader.py").write_text("def f(): ...\n", encoding="utf-8")
    use = "from exactdocs.catalog.a._reader import f\nf()\n"
    (root / CATALOG / "y.py").write_text(use, encoding="utf-8")
    (root / EXPOSURE).write_text(REAL, encoding="utf-8")
    record(root, row() + f"{CATALOG}a/_reader.py\tsingle-importer\tf\t1\t{CATALOG}a.py\n")
    observed(root, size(), dict(F, path=f"{CATALOG}a/_reader.py"))
    with pytest.raises(ValueError, match="no source"):
        verify(root, sha)


def test_release_onto_a_base_without_the_list_is_bounded_by_the_list(repo):
    """``main`` predates ``single-importer``: no list and a checker blind to it. The list the
    change brings is the reviewed bound, so ``f``, which it leaves out, is new debt."""
    root, _ = repo
    base(root, ledger="")
    git("rm", "-q", f"{ADOPTED}/single-importer.tsv", cwd=root)
    main = commit(root, "main: before the rule and its list")
    (root / EXPOSURE).write_text(REAL, encoding="utf-8")
    (root / ADOPTED).mkdir(exist_ok=True)
    (root / ADOPTED / "single-importer.tsv").write_text("", encoding="utf-8")
    record(root, row() + LONE)
    observed(root, size(), F)
    with pytest.raises(ValueError, match="new debt"):
        verify(root, main)


def test_a_list_deleted_before_the_release_does_not_widen_the_release(repo):
    """Develop deleted the list before ``main`` had the rule (#975). ``main`` has no list and
    its checker reports no ``single-importer`` finding, so the release admits none of them."""
    root, _ = repo
    base(root, ledger="")
    git("rm", "-q", f"{ADOPTED}/single-importer.tsv", cwd=root)
    main = commit(root, "main: before the rule and its list")
    (root / EXPOSURE).write_text(REAL, encoding="utf-8")
    (root / ADOPTED).mkdir()
    admit_f(root)
    commit(root, "develop: the rule and its list")
    git("rm", "-q", f"{ADOPTED}/single-importer.tsv", cwd=root)
    with pytest.raises(ValueError, match="new debt"):
        verify(root, main)


def test_a_new_rule_without_a_list_admits_nothing(repo):
    """The base's checker predates ``single-importer`` and the base has no list for it. A
    change that adds the rule without a list gets none of its findings in the base tree."""
    root, _ = repo
    base(root, ledger="")
    git("rm", "-q", f"{ADOPTED}/single-importer.tsv", cwd=root)
    sha = commit(root, "a base before the rule")
    (root / EXPOSURE).write_text(REAL, encoding="utf-8")
    record(root, row() + LONE)
    observed(root, size(), F)
    with pytest.raises(ValueError, match="new debt"):
        verify(root, sha)


def test_a_fix_to_a_rule_the_base_reports_admits_without_a_list(repo):
    """The base has no list but its checker reports ``g``, so it has the rule. A fix that also
    finds ``f`` admits it, as a later fix to a rule ``main`` records does at the release."""
    root, _ = repo
    lone_g = LONE.replace("x.py", "w.py").replace("\tf\t", "\tg\t")
    base(root, ledger=lone_g)
    (root / EXPOSURE).write_text(
        REAL.replace("if len(users) == 1 and", 'if len(users) == 1 and name != "f" and'),
        encoding="utf-8",
    )
    (root / CATALOG / "w.py").write_text("def g(): ...\n", encoding="utf-8")
    (root / CATALOG / "v.py").write_text(
        "from exactdocs.catalog.w import g\ng()\n", encoding="utf-8"
    )
    git("rm", "-q", f"{ADOPTED}/single-importer.tsv", cwd=root)
    sha = commit(root, "a base that reports g but not f")
    (root / EXPOSURE).write_text(REAL, encoding="utf-8")
    record(root, row() + lone_g + LONE)
    observed(root, size(), dict(F, path=f"{CATALOG}w.py", symbol="g"), F)
    verify(root, sha)


@pytest.mark.parametrize("copy_first", [False, True], ids=["one-change", "copy-first"])
def test_moving_the_step_type_lists_takes_two_changes(repo, copy_first):
    """A change that renames the step type list and points its checker at the new name fails
    closed: the changed checker finds no list in the base tree. Copying the list under its new
    name first lets the switch land, since the base then has both names."""
    root, _ = repo
    contract = "exactdocs.catalog.x.f\n"
    sha = base(root, contract=contract, ledger="")
    moved = CONTRACTS.with_name("steps-1.txt")
    if copy_first:
        (root / moved).write_text(contract, encoding="utf-8")
        sha = commit(root, "the list under its new name too")
    contracts = root / ARCHCHECK / "constants" / "_contracts.py"
    text = contracts.read_text(encoding="utf-8").replace('"jobs-*-types.txt"', '"steps-*.txt"')
    contracts.write_text(text, encoding="utf-8")
    if copy_first:
        git("rm", "-q", str(CONTRACTS), cwd=root)
    else:
        git("mv", str(CONTRACTS), str(moved), cwd=root)
    record(root, row())
    observed(root, size())
    if copy_first:
        verify(root, sha)
    else:
        with pytest.raises(ValueError, match=f"base at {sha} with the changed checker"):
            verify(root, sha)


def test_a_checker_that_imports_a_new_helper_fails_closed(repo):
    """Only ``archcheck/`` and ``report_modules.py`` of the change run on the base tree."""
    root, _ = repo
    sha = base(root, ledger="")
    helper = root / REPORT.with_name("inventory.py")
    helper.write_text("from archcheck import read_sources\nREAD = read_sources\n", encoding="utf-8")
    report = root / REPORT
    text = report.read_text(encoding="utf-8").replace(
        "from archcheck import read_sources", "from inventory import READ as read_sources"
    )
    assert text != report.read_text(encoding="utf-8")
    report.write_text(text, encoding="utf-8")
    record(root, row())
    observed(root, size())
    with pytest.raises(ValueError, match=f"base at {sha} with the changed checker"):
        verify(root, sha)


def test_a_changed_checker_that_crashes_on_the_base_fails_closed(repo):
    root, _ = repo
    sha = base(root, ledger="")
    (root / EXPOSURE).write_text(REAL + "\nraise SystemExit(3)\n", encoding="utf-8")
    record(root, row())
    observed(root, size())
    with pytest.raises(ValueError, match=f"base at {sha} with the changed checker"):
        verify(root, sha)


def test_an_admitted_row_does_not_follow_a_delete_and_an_unrelated_add(repo):
    """``x.py`` is deleted and an unrelated ``z.py`` gets its own ``f``: not a rename."""
    root, _ = repo
    sha = base(root, ledger="")
    (root / EXPOSURE).write_text(REAL, encoding="utf-8")
    git("rm", "-q", f"{CATALOG}x.py", cwd=root)
    (root / CATALOG / "z.py").write_text(
        '"""Unrelated."""\n\nimport os\n\n\ndef f():\n    return os.sep\n', encoding="utf-8"
    )
    use = "from exactdocs.catalog.z import f\nf()\n"
    (root / CATALOG / "y.py").write_text(use, encoding="utf-8")
    admit_f(root, at="z.py")
    with pytest.raises(ValueError, match=r"raises|new debt"):
        verify(root, sha)
