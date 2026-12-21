"""A fifth field that the release to main still needs cannot be dropped on develop (#956)."""

import pytest

from archcheck.constants import CHECKED_BRANCH, RELEASE_BRANCH
from check_debt import verify
from debt_repo import CATALOG, commit, lines, observed, record, row, size
from fixture_repo import git

HELPER = f"{CATALOG}a/reader.py\tclass-helper\tReader.load\t1"


def split_on_develop(root):
    """Main has ``a.py`` with a helper. Develop's one checked change splits it into ``a/``.

    Returns:
        The commit of main and the commit of develop.
    """
    (root / CATALOG / "a.py").write_text(lines(450))
    record(root, f"{CATALOG}a.py\tclass-helper\tReader.load\t1\n" + row(excess=150))
    main = commit(root, "main: 450 lines and one helper")
    (root / CATALOG / "a").mkdir(exist_ok=True)
    git("mv", f"{CATALOG}a.py", f"{CATALOG}a/_legacy.py", cwd=root)
    (root / CATALOG / "a/_legacy.py").write_text(lines(380))
    record(root, row("a/_legacy.py", 80, "a.py") + f"{HELPER}\t{CATALOG}a.py\n")
    helper = dict(size("a/reader.py"), rule="class-helper", symbol="Reader.load", value=1)
    observed(root, size("a/_legacy.py", 380), helper)
    verify(root, main)
    develop = commit(root, "develop: split a.py")
    git("update-ref", f"refs/remotes/{RELEASE_BRANCH}", main, cwd=root)
    git("update-ref", f"refs/remotes/{CHECKED_BRANCH}", develop, cwd=root)
    return main, develop


def test_dropping_a_field_main_still_needs_is_refused_against_develop(repo):
    root, _ = repo
    main, develop = split_on_develop(root)
    record(root, row("a/_legacy.py", 80, "a.py") + f"{HELPER}\n")
    with pytest.raises(ValueError, match="new debt"):
        verify(root, main)
    with pytest.raises(ValueError, match=r"fifth field .*a/reader\.py.*Keep .*a\.py"):
        verify(root, develop)


def test_dropping_a_field_passes_once_main_has_the_row_at_its_new_path(repo):
    root, _ = repo
    _, develop = split_on_develop(root)
    git("update-ref", f"refs/remotes/{RELEASE_BRANCH}", develop, cwd=root)
    record(root, row("a/_legacy.py", 80) + f"{HELPER}\n")
    verify(root, develop)


def test_dropping_a_field_passes_without_the_release_branch(repo):
    """A clone without ``origin/main`` has nothing to keep the field for: CI fetches it."""
    root, _ = repo
    _, develop = split_on_develop(root)
    git("update-ref", "-d", f"refs/remotes/{RELEASE_BRANCH}", cwd=root)
    record(root, row("a/_legacy.py", 80, "a.py") + f"{HELPER}\n")
    verify(root, develop)


def test_the_check_against_main_itself_is_left_to_the_ratchet(repo):
    """Against main's own commit the comparison already reads main, rename of a leftover included.

    Main has the split. Develop then renames the leftover to a sibling, which Git pairs and the
    check follows. Dropping its field is refused against develop, as main has the row on the
    old leftover, and passes against main, where the followed rename holds the row.
    """
    root, _ = repo
    _, released = split_on_develop(root)
    git("update-ref", f"refs/remotes/{RELEASE_BRANCH}", released, cwd=root)
    git("mv", f"{CATALOG}a/_legacy.py", f"{CATALOG}a/_core.py", cwd=root)
    record(root, row("a/_core.py", 80, "a.py") + f"{HELPER}\t{CATALOG}a.py\n")
    observed(
        root,
        size("a/_core.py", 380),
        dict(size("a/reader.py"), rule="class-helper", symbol="Reader.load", value=1),
    )
    verify(root, released)
    renamed = commit(root, "develop: rename the leftover")
    git("update-ref", f"refs/remotes/{CHECKED_BRANCH}", renamed, cwd=root)
    record(root, row("a/_core.py", 80) + f"{HELPER}\t{CATALOG}a.py\n")
    with pytest.raises(ValueError, match="fifth field"):
        verify(root, renamed)
    verify(root, released)
