"""Rows a split left on ``a/_unsplit.py`` in place of ``a.py`` move anywhere under ``a/`` (#950).

Each moved row keeps ``a.py`` as its fifth field, so the same row finds its source in a develop
base, where the rows sit on ``a/_unsplit.py``, and in a main base that still has them on ``a.py``.
"""

import pytest

from archcheck.constants import DEBT_OWNERS
from check_debt import verify
from debt_renames import renames
from debt_repo import CATALOG, commit, lines, observed, row, size
from debt_repo import record as write
from fixture_repo import git

ORIGIN = f"{CATALOG}a.py"
UNSPLIT = f"{CATALOG}a/_unsplit.py"
RETRIEVAL = DEBT_OWNERS["retrieval"]


def record(root, catalog, retrieval=""):
    """Write the catalog and retrieval shards with their rows in ledger order."""
    ordered = ("".join(sorted(text.splitlines(keepends=True))) for text in (catalog, retrieval))
    write(root, next(ordered), retrieval=next(ordered))


def helper(path, symbol="A.x", value=1, at=CATALOG):
    return dict(size(path, at=at), rule="class-helper", symbol=symbol, value=value)


def helper_row(path, symbol="A.x", value=1, origin=ORIGIN, at=CATALOG):
    field = f"\t{origin}" if origin else ""
    return f"{at}{path}\tclass-helper\t{symbol}\t{value}{field}\n"


def leftovers(root, held="a/_unsplit.py"):
    """Commit ``a.py`` replaced by a package: one 400-line module holds its rows."""
    (root / CATALOG / "a.py").unlink()
    (root / CATALOG / held).parent.mkdir(parents=True, exist_ok=True)
    (root / CATALOG / held).write_text(lines(400))
    record(
        root,
        row(held, 100, "a.py") + helper_row(held) + helper_row(held, "B.y"),
    )
    return commit(root, "a.py split into a package")


def kept(*rows):
    """The head ledger: what stays on ``_unsplit.py`` plus the given rows."""
    return "".join([row("a/_unsplit.py", 100, "a.py"), helper_row("a/_unsplit.py", "B.y"), *rows])


def measured(root, *moved):
    observed(root, size("a/_unsplit.py", 400), helper("a/_unsplit.py", "B.y"), *moved)


@pytest.mark.parametrize("path", ["a/_reader.py", "a/_reader/load.py"])
def test_a_leftover_row_moves_to_a_sibling_with_the_original_module_as_its_origin(repo, path):
    root, _ = repo
    base = leftovers(root)
    record(root, kept(helper_row(path)))
    measured(root, helper(path))
    verify(root, base)


@pytest.mark.parametrize(
    ("moved", "observed_row", "error"),
    [
        (helper_row("a/_reader.py", value=2), helper("a/_reader.py", value=2), "excess grew"),
        (helper_row("b.py"), helper("b.py"), "outside the split package"),
        (helper_row("a/existing.py"), helper("a/existing.py"), "destination already existed"),
        (row("a/_p.py", 10, "a.py"), size("a/_p.py", 310), "source finding still present"),
        (helper_row("a/_reader.py", origin=""), helper("a/_reader.py"), "new debt"),
        (helper_row("a/_reader.py", origin=f"{CATALOG}b.py"), helper("a/_reader.py"), "no source"),
        (helper_row("a/_reader.py", origin=UNSPLIT), helper("a/_reader.py"), "outside the split"),
    ],
)
def test_a_leftover_row_cannot_grow_leave_the_package_or_appear_from_nowhere(
    repo, moved, observed_row, error
):
    root, _ = repo
    base = leftovers(root)
    record(root, kept(moved))
    measured(root, observed_row)
    with pytest.raises(ValueError, match=error):
        verify(root, base)


def test_a_leftover_row_cannot_move_into_another_owners_file(repo):
    root, _ = repo
    base = leftovers(root)
    record(root, kept(), retrieval=helper_row("x.py", at=RETRIEVAL))
    measured(root, helper("x.py", at=RETRIEVAL))
    with pytest.raises(ValueError, match="another owner's file"):
        verify(root, base)


@pytest.mark.parametrize(
    "rows",
    [
        [helper_row("a/_p.py"), helper_row("a/_q.py")],
        [helper_row("a/_p.py"), helper_row("a/_unsplit/x.py", origin=UNSPLIT)],
    ],
)
def test_two_siblings_cannot_claim_one_leftover_row(repo, rows):
    root, _ = repo
    base = leftovers(root)
    record(root, kept(*rows))
    paths = [line.split("\t")[0].removeprefix(CATALOG) for line in rows]
    measured(root, *(helper(path) for path in paths))
    with pytest.raises(ValueError, match="another destination"):
        verify(root, base)


def test_a_leftover_size_row_must_still_shrink_at_a_sibling(repo):
    root, _ = repo
    base = leftovers(root)
    rest = helper_row("a/_unsplit.py", "B.y")
    record(root, row("a/_rest.py", 100, "a.py") + rest)
    observed(root, size("a/_rest.py", 400), helper("a/_unsplit.py", "B.y"))
    with pytest.raises(ValueError, match="numeric excess must shrink"):
        verify(root, base)
    record(root, row("a/_rest.py", 99, "a.py") + rest)
    observed(root, size("a/_rest.py", 399), helper("a/_unsplit.py", "B.y"))
    verify(root, base)


@pytest.mark.parametrize("sibling", ["a/_reader.py", "a/_reader/core.py"])
def test_deleting_the_leftover_works_when_git_pairs_it_with_a_sibling(repo, sibling):
    """``_reader`` keeps 250 of the 400 lines, so Git reports a rename. It is still a split."""
    root, _ = repo
    base = leftovers(root)
    (root / CATALOG / "a/_unsplit.py").unlink()
    (root / CATALOG / sibling).parent.mkdir(parents=True, exist_ok=True)
    (root / CATALOG / sibling).write_text(lines(250))
    (root / CATALOG / "a/_writer.py").write_text("".join(f"w_{n} = {n}\n" for n in range(150)))
    git("add", "-A", cwd=root)
    assert renames(root, base, {}) == {UNSPLIT: f"{CATALOG}{sibling}"}
    record(root, helper_row(sibling) + helper_row("a/_writer.py", "B.y"))
    observed(root, helper(sibling), helper("a/_writer.py", "B.y"))
    verify(root, base)


def test_a_row_moved_twice_passes_against_develop_and_against_main(repo):
    """main still has the rows on ``a.py``. develop splits it, then moves one row twice."""
    root, _ = repo
    (root / CATALOG / "a.py").write_text(lines(320))
    record(root, row() + helper_row("a.py", origin=""))
    main = commit(root, "main: rows on a.py")
    (root / CATALOG / "a").mkdir(exist_ok=True)
    git("mv", f"{CATALOG}a.py", UNSPLIT, cwd=root)
    steps = [
        (row("a/_unsplit.py", 19, "a.py") + helper_row("a/_unsplit.py"), helper("a/_unsplit.py")),
        (row("a/_unsplit.py", 19, "a.py") + helper_row("a/_reader.py"), helper("a/_reader.py")),
        (row("a/_unsplit.py", 19, "a.py") + helper_row("a/_writer.py"), helper("a/_writer.py")),
    ]
    previous = main
    for ledger, moved in steps:
        (root / UNSPLIT).write_text(lines(319))
        record(root, ledger)
        observed(root, size("a/_unsplit.py", 319), moved)
        verify(root, previous)
        previous = commit(root, "develop: one change")
    verify(root, main)


def test_a_stale_fifth_field_opens_no_package(repo):
    """``b/x.py`` came from ``b.py`` and was moved whole to ``q/_unsplit.py``, field kept."""
    root, _ = repo
    (root / CATALOG / "b").mkdir()
    (root / CATALOG / "b/x.py").write_text(lines(320))
    record(root, row() + helper_row("b/x.py", origin=f"{CATALOG}b.py"))
    split = commit(root, "b/x.py was split from b.py")
    (root / CATALOG / "q").mkdir()
    git("mv", f"{CATALOG}b/x.py", f"{CATALOG}q/_unsplit.py", cwd=root)
    record(root, row() + helper_row("q/_unsplit.py", origin=f"{CATALOG}b.py"))
    observed(root, size(), helper("q/_unsplit.py"))
    verify(root, split)
    moved = commit(root, "q/_unsplit.py moved whole")
    for path in ("b/new.py", "q/new.py"):
        record(root, row() + helper_row(path, origin=f"{CATALOG}b.py"))
        observed(root, size(), helper(path))
        with pytest.raises(ValueError, match="no source"):
            verify(root, moved)


def test_renaming_an_origin_that_still_exists_opens_no_package(repo):
    """``a.py`` still sits next to ``a/``, so ``a/_unsplit.py`` did not replace it."""
    root, _ = repo
    (root / CATALOG / "a.py").write_text(lines(320))
    record(root, row() + row("a/_unsplit.py", 30, "a.py") + helper_row("a/_unsplit.py"))
    base = commit(root, "a/_unsplit.py next to a.py")
    rest = row("a/_unsplit.py", 30, "a.py")
    record(root, row() + rest + helper_row("a/_reader.py"))
    observed(root, size(), size("a/_unsplit.py", 330), helper("a/_reader.py"))
    with pytest.raises(ValueError, match="no source"):
        verify(root, base)
    (root / RETRIEVAL).mkdir(parents=True)
    git("mv", ORIGIN, f"{RETRIEVAL}z.py", cwd=root)
    record(
        root,
        row("a/_unsplit.py", 30),
        retrieval=row("z.py", at=RETRIEVAL)
        + helper_row("z/new.py", origin=f"{RETRIEVAL}z.py", at=RETRIEVAL),
    )
    observed(
        root,
        size("a/_unsplit.py", 330),
        size("z.py", at=RETRIEVAL),
        helper("z/new.py", at=RETRIEVAL),
    )
    with pytest.raises(ValueError, match="no source"):
        verify(root, base)


def test_a_base_field_naming_another_owner_opens_no_package(repo):
    root, _ = repo
    (root / CATALOG / "a.py").unlink()
    record(root, helper_row("a/_unsplit.py", origin=f"{RETRIEVAL}z.py"))
    base = commit(root, "a hand-edited base")
    record(root, "", retrieval=helper_row("z/new.py", origin=f"{RETRIEVAL}z.py", at=RETRIEVAL))
    observed(root, helper("z/new.py", at=RETRIEVAL))
    with pytest.raises(ValueError, match="no source"):
        verify(root, base)


def test_a_row_deeper_in_the_package_keeps_the_old_range(repo):
    """Only a module directly in ``a/`` replaced ``a.py``: ``a/_index/_fusion.py`` did not."""
    root, _ = repo
    (root / CATALOG / "a.py").unlink()
    record(root, helper_row("a/_index/_fusion.py"))
    base = commit(root, "a deep leaf")
    record(root, helper_row("a/_providers/x.py"))
    observed(root, helper("a/_providers/x.py"))
    with pytest.raises(ValueError, match="no source"):
        verify(root, base)
    record(root, helper_row("a/_index/_fusion/x.py", origin=f"{CATALOG}a/_index/_fusion.py"))
    observed(root, helper("a/_index/_fusion/x.py"))
    verify(root, base)


@pytest.mark.parametrize(
    ("target", "field"), [("a/_core.py", ""), ("a/_core.py", "a.py"), ("a/_core/main.py", "")]
)
def test_a_leftover_renamed_whole_keeps_its_rows_while_another_row_names_its_origin(
    repo, target, field
):
    """``a/_index/x.py`` names ``a.py`` for good. Nothing takes a row from ``_unsplit.py``."""
    root, _ = repo
    leftovers(root)
    record(root, kept(helper_row("a/_index/x.py", "C.z")))
    base = commit(root, "a row in a subpackage names a.py")
    (root / CATALOG / target).parent.mkdir(exist_ok=True)
    git("mv", UNSPLIT, f"{CATALOG}{target}", cwd=root)
    origin = ORIGIN if field else ""
    record(
        root,
        row(target, 100, field)
        + helper_row(target, "B.y", origin=origin)
        + helper_row("a/_index/x.py", "C.z"),
    )
    observed(
        root,
        size(target, 400),
        helper(target, "B.y"),
        helper("a/_index/x.py", "C.z"),
    )
    verify(root, base)


def test_a_leftover_renamed_beside_a_move_from_another_leftover(repo):
    root, _ = repo
    base = leftovers(root)
    (root / CATALOG / "a/_rest.py").write_text("".join(f"rest_{n} = {n}\n" for n in range(200)))
    record(root, kept(helper_row("a/_rest.py")))
    measured(root, helper("a/_rest.py"))
    verify(root, base)
    base = commit(root, "A.x moved to a/_rest.py")
    git("mv", f"{CATALOG}a/_rest.py", f"{CATALOG}a/_renamed.py", cwd=root)
    record(
        root,
        row("a/_unsplit.py", 100, "a.py")
        + helper_row("a/_p.py", "B.y")
        + helper_row("a/_renamed.py"),
    )
    observed(root, size("a/_unsplit.py", 400), helper("a/_p.py", "B.y"), helper("a/_renamed.py"))
    verify(root, base)


@pytest.mark.parametrize("field", ["a.py", ""])
def test_a_renamed_leftover_reaches_main_only_with_its_original_module(repo, field):
    """main still has the rows on ``a.py``. Another row names ``a.py``, so Git's pair is a split."""
    root, _ = repo
    (root / CATALOG / "a.py").write_text(lines(320))
    record(root, row() + helper_row("a.py", origin="") + helper_row("a.py", "C.z", origin=""))
    main = commit(root, "main: rows on a.py")
    git("mv", ORIGIN, UNSPLIT, cwd=root)
    (root / UNSPLIT).write_text(lines(319))
    git("add", UNSPLIT, cwd=root)
    deep = helper_row("a/_index/x.py", "C.z")
    record(root, row("a/_unsplit.py", 19, "a.py") + helper_row("a/_unsplit.py") + deep)
    deep_seen = helper("a/_index/x.py", "C.z")
    observed(root, size("a/_unsplit.py", 319), helper("a/_unsplit.py"), deep_seen)
    verify(root, main)
    split = commit(root, "develop: split a.py")
    git("mv", UNSPLIT, f"{CATALOG}a/_core.py", cwd=root)
    origin = ORIGIN if field else ""
    record(root, row("a/_core.py", 19, field) + helper_row("a/_core.py", origin=origin) + deep)
    observed(root, size("a/_core.py", 319), helper("a/_core.py"), deep_seen)
    verify(root, split)
    commit(root, "develop: rename the leftover")
    if field:
        verify(root, main)
    else:
        with pytest.raises(ValueError, match="new debt"):
            verify(root, main)


def renamed_leftover(root):
    """main has the rows on ``a.py``. develop renamed it to ``a/_unsplit.py``: no fifth field."""
    (root / CATALOG / "a.py").write_text(lines(320))
    record(root, row() + helper_row("a.py", origin="") + helper_row("a.py", "B.y", origin=""))
    main = commit(root, "main: rows on a.py")
    git("mv", ORIGIN, UNSPLIT, cwd=root)
    record(
        root,
        row("a/_unsplit.py")
        + helper_row("a/_unsplit.py", origin="")
        + helper_row("a/_unsplit.py", "B.y", origin=""),
    )
    observed(root, size("a/_unsplit.py"), helper("a/_unsplit.py"), helper("a/_unsplit.py", "B.y"))
    verify(root, main)
    return main, commit(root, "develop: a.py renamed into its package")


@pytest.mark.parametrize("text", [lines(319), "".join(f"r_{n} = {n}\n" for n in range(319))])
def test_a_renamed_leftover_moves_whole_to_a_sibling_against_develop_and_main(repo, text):
    """identity's ``models/_unsplit.py`` in #960 (#961). Git pairs the two only if text is kept."""
    root, _ = repo
    main, develop = renamed_leftover(root)
    (root / UNSPLIT).unlink()
    (root / CATALOG / "a/_reader.py").write_text(text)
    git("add", "-A", cwd=root)
    moved = row("a/_reader.py", 19, "a.py") + helper_row("a/_reader.py")
    record(root, moved + helper_row("a/_reader.py", "B.y"))
    observed(root, size("a/_reader.py", 319), helper("a/_reader.py"), helper("a/_reader.py", "B.y"))
    verify(root, develop)
    verify(root, main)


@pytest.mark.parametrize("field", ["a.py", ""])
def test_a_row_moves_off_a_renamed_leftover_whose_other_rows_name_its_origin(repo, field):
    """main reads ``a.py`` to ``a/_unsplit.py`` as a split once a row names ``a.py``."""
    root, _ = repo
    main, develop = renamed_leftover(root)
    (root / UNSPLIT).write_text(lines(319))
    origin = ORIGIN if field else ""
    rest = row("a/_unsplit.py", 19, field) + helper_row("a/_unsplit.py", "B.y", origin=origin)
    record(root, rest + helper_row("a/_reader.py"))
    observed(
        root, size("a/_unsplit.py", 319), helper("a/_unsplit.py", "B.y"), helper("a/_reader.py")
    )
    verify(root, develop)
    if field:
        verify(root, main)
    else:
        with pytest.raises(ValueError, match="new debt"):
            verify(root, main)


def test_only_a_leftover_row_gains_the_module_it_replaced_as_its_fifth_field(repo):
    root, _ = repo
    _, develop = renamed_leftover(root)
    record(
        root,
        row("a/_unsplit.py")
        + helper_row("a/_unsplit.py", origin="")
        + helper_row("a/_unsplit.py", "B.y", origin=f"{CATALOG}b.py"),
    )
    with pytest.raises(ValueError, match="unexpected transfer"):
        verify(root, develop)


@pytest.mark.parametrize("path", ["b.py", "a/_index/x.py"])
def test_a_row_with_no_fifth_field_outside_the_leftovers_stays_put(repo, path):
    """Only a module directly in ``a/`` replaced ``a.py``, whatever its rows' fifth field."""
    root, _ = repo
    (root / CATALOG / "a.py").unlink()
    record(root, helper_row(path, origin=""))
    base = commit(root, "a row with no fifth field beside the leftovers")
    record(root, helper_row("a/_reader.py"))
    observed(root, helper("a/_reader.py"))
    with pytest.raises(ValueError, match="no source"):
        verify(root, base)
