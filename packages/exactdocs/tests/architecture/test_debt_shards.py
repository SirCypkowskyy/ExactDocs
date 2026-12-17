"""Check the layout of the per-owner ledger and that the base is read only from its shards."""

import sys

import pytest

from archcheck import debt
from archcheck.constants import DEBT, DEBT_OWNERS, DEBT_SHARDS
from archcheck.debt import delta, join, parse_ledger, render, split
from check_debt import main, verify
from debt_repo import CATALOG, commit, observed, record, row, size
from fixture_repo import git

IDENTITY = DEBT_OWNERS["identity"]


def refused(root, base, monkeypatch, capsys):
    monkeypatch.chdir(root)
    monkeypatch.setattr(sys, "argv", ["check_debt.py", "--base", base])
    assert main() == 1
    return capsys.readouterr().err


def write(name, text):
    return lambda shards: (shards / name).write_text(text, encoding="utf-8")


@pytest.mark.parametrize(
    ("change", "measured", "error"),
    [
        (lambda shards: (shards / "usage.tsv").unlink(), size(), "missing debt shard usage.tsv"),
        (
            lambda shards: (shards / "catalog.tsv").rename(shards / "search.tsv"),
            size(),
            "missing debt shard catalog.tsv",
        ),
        (write("search.tsv", ""), size(), "unexpected debt file search.tsv"),
        (write("notes.md", ""), size(), "unexpected debt file notes.md"),
        (write("../debt.tsv", row()), size(), "unexpected flat ledger"),
        (write("identity.tsv", row()), size(), "duplicate debt entry"),
        (
            write("catalog.tsv", row(at=IDENTITY)),
            size(at=IDENTITY),
            f"misplaced debt entry {IDENTITY}a.py in catalog.tsv",
        ),
        (
            write("catalog.tsv", row(at="scripts/")),
            size(at="scripts/"),
            "no debt shard owns scripts/a.py",
        ),
    ],
)
def test_ci_refuses_a_broken_shard_layout(repo, change, measured, error, monkeypatch, capsys):
    root, base = repo
    observed(root, measured)
    change(root / DEBT_SHARDS)
    assert error in refused(root, base, monkeypatch, capsys)


KERNEL = row("src/k.py", 7, at=DEBT_OWNERS["kernel"])
MOVED = row("a/b.py", 5, "a.py")
WEB = row("src/a.ts", 3, at="web/")
FLAT = KERNEL + MOVED + WEB


def test_every_field_survives_the_split_and_the_union():
    shards = split(*parse_ledger(FLAT))
    assert {name: text for name, text in shards.items() if text} == {
        "kernel.tsv": KERNEL,
        "catalog.tsv": MOVED,
        "web.tsv": WEB,
    }
    assert set(shards) == {f"{owner}.tsv" for owner in DEBT_OWNERS}
    assert render(*join(shards)) == FLAT


@pytest.mark.parametrize("shards", [False, True], ids=["flat file only", "flat file and shards"])
def test_a_base_with_a_flat_ledger_is_refused(repo, shards):
    root, _ = repo
    if not shards:
        git("rm", "-r", "-q", str(DEBT_SHARDS), cwd=root)
    (root / DEBT).write_text(row(), encoding="utf-8")
    base = commit(root, "flat")
    (root / DEBT).unlink()
    record(root, row())
    observed(root, size())
    with pytest.raises(ValueError, match=rf"unexpected flat ledger .* at {base}$"):
        verify(root, base)


def test_each_changed_row_is_printed_from_its_own_finding(monkeypatch):
    """The diff must not depend on the order in which the ledger is rendered."""
    before = {(f"{CATALOG}a.py", "module-size", "lines"): 20}
    key_b = (f"{CATALOG}b.py", "x", "y")
    after = {(f"{CATALOG}a.py", "module-size", "lines"): 10, key_b: 1}
    rendered = debt.render
    monkeypatch.setattr(
        debt,
        "render",
        lambda entries, transfers: "".join(reversed(rendered(entries, transfers).splitlines(True))),
    )
    assert delta(before, {}, after, {key_b: f"{CATALOG}a.py"}) == [
        f"-{CATALOG}a.py\tmodule-size\tlines\t20",
        f"+{CATALOG}a.py\tmodule-size\tlines\t10",
        f"+{CATALOG}b.py\tx\ty\t1\t{CATALOG}a.py",
    ]


def test_existing_debt_cannot_gain_a_transfer_source(repo, monkeypatch, capsys):
    root, base = repo
    record(root, row(source="b.py"))
    observed(root, size())
    assert "unexpected transfer on existing debt" in refused(root, base, monkeypatch, capsys)


def test_a_transfer_cannot_claim_debt_from_another_shard(repo):
    root, _ = repo
    record(root, identity=row(at=IDENTITY))
    base = commit(root, "identity owes")
    record(root, f"{CATALOG}a/b.py\tmodule-size\tlines\t10\t{IDENTITY}a.py\n")
    observed(root, size("a/b.py", 310))
    with pytest.raises(ValueError, match="into another owner's file"):
        verify(root, base)


def test_two_branches_paying_down_different_shards_merge_into_one_delta(repo, capsys):
    root, _ = repo
    theirs = row(at=IDENTITY)
    record(root, row(), identity=theirs)
    base = commit(root, "two owners")
    git("switch", "-q", "-c", "catalog", cwd=root)
    record(root, row(excess=10), identity=theirs)
    commit(root, "shrink the catalog module")
    git("switch", "-q", "-c", "identity", base, cwd=root)
    record(root, row(), identity="")
    commit(root, "fix the identity module")
    git("-c", "user.name=Test", "-c", "user.email=test@example.com", "merge", "catalog", cwd=root)
    observed(root, size(lines=310))
    verify(root, base)
    assert capsys.readouterr().out == (
        f"-{row()}+{row(excess=10)}-{theirs}"
        f"Compared 2 base findings owing 40 at {base} with 1 owing 10 now. 3 rows changed.\n"
    )
