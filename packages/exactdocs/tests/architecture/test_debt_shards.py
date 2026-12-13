"""Check the layout of the per-owner ledger and its comparison with either base format."""

import sys

import pytest

from archcheck.constants import DEBT, DEBT_OWNERS, DEBT_SHARDS
from archcheck.debt import parse_ledger, render
from archcheck.shards import join, split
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


@pytest.fixture
def flat_base(repo):
    """A base from before the shards, with findings under three owners."""
    root, _ = repo
    git("rm", "-r", "-q", str(DEBT_SHARDS), cwd=root)
    (root / DEBT).write_text(FLAT, encoding="utf-8")
    observed(
        root,
        size("a/b.py", 305),
        size("src/k.py", 307, at=DEBT_OWNERS["kernel"]),
        web=[size("src/a.ts", 303, at="web/")],
    )
    return root, commit(root, "flat")


def test_the_split_alone_changes_nothing_against_a_flat_base(flat_base, capsys):
    root, base = flat_base
    with pytest.raises(ValueError, match="unexpected flat ledger"):
        verify(root, base)
    (root / DEBT).unlink()
    record(root, MOVED, kernel=KERNEL, web=WEB)
    verify(root, base)
    assert capsys.readouterr().out == (
        f"Compared 3 base findings owing 15 at {base} with 3 owing 15 now. 0 rows changed.\n"
    )


def test_a_split_that_drops_a_row_fails_against_a_flat_base(flat_base):
    root, base = flat_base
    (root / DEBT).unlink()
    record(root, MOVED, web=WEB)
    with pytest.raises(ValueError, match="unrecorded debt"):
        verify(root, base)


def test_a_transfer_cannot_claim_debt_from_another_shard(repo):
    root, _ = repo
    record(root, identity=row(at=IDENTITY))
    base = commit(root, "identity owes")
    record(root, f"{CATALOG}a/b.py\tmodule-size\tlines\t10\t{IDENTITY}a.py\n")
    observed(root, size("a/b.py", 310))
    with pytest.raises(ValueError, match="outside the split package"):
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
