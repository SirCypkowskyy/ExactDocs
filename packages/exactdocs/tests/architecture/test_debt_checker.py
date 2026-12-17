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
