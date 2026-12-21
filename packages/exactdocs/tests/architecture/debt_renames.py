"""Carry the base ledger over the files Git reports as renamed."""

from collections.abc import Iterable, Mapping
from itertools import pairwise, starmap, takewhile
from pathlib import Path, PurePosixPath

from archcheck.constants import CHECKED_BRANCH, DIRECTORY_RULES
from archcheck.debt_measure import Entries, Transfers
from local_git import git


def compose(steps: Iterable[dict[str, str]], splits: Mapping[str, str]) -> dict[str, str]:
    """Chain the renames of successive changes into one map from the first paths to the last.

    A pair whose new path lies under the old module's package can be a split or the whole
    module moving into its own package, and Git cannot tell which. The change's ledger says:
    when a row names the old path in its fifth field, the pair is a split and ends the chain
    at the old path. Otherwise it is followed like any rename. Neither reading admits debt:
    a followed module cannot grow and gives nothing to other files, and a split must shrink.
    A module left by an earlier split, such as ``models/_unsplit.py``, is split the same way
    when Git pairs it with a path deeper in its directory. Paired with a module beside it,
    it is followed: that module then holds its rows as a leftover too.

    Args:
        steps: New path by old path for each change, oldest first.
        splits: For each path the checked ledger splits, the directory its pieces may fill.

    Returns:
        Current path by the path each file had before the first change.
    """
    current: dict[str, str] = {}
    for step in steps:
        first = {now: origin for origin, now in current.items()}
        for old, new in step.items():
            deeper = PurePosixPath(new).parent != PurePosixPath(old).parent
            if not (old in splits and deeper and PurePosixPath(new).is_relative_to(splits[old])):
                current[first.get(old, old)] = new
    return current


def follow_renames(
    before: Entries, previous: Transfers, renames: dict[str, str]
) -> tuple[Entries, Transfers]:
    """Carry the base ledger over the files Git says the change renamed.

    A finding of a renamed file is then the same finding at its new path, held by the same
    rules as one that never moved: it cannot grow and needs no origin column. Git pairs each
    deleted file with at most one added file by content, so an allowance cannot be claimed
    by an unrelated file or divided among several. A row of ``DIRECTORY_RULES`` stays where
    it is: it describes a directory, and Git pairs ``__init__.py`` files on a docstring.

    Args:
        before: Trusted base measurements.
        previous: Origins already reviewed in the base.
        renames: New path by old path.

    Returns:
        Both inventories keyed by the paths in the checked tree.
    """
    moved = {
        key: key if key[1] in DIRECTORY_RULES else (renames.get(key[0], key[0]), *key[1:])
        for key in before
    }
    return (
        {moved[key]: value for key, value in before.items()},
        {moved[key]: renames.get(origin, origin) for key, origin in previous.items()},
    )


def renames(root: Path, sha: str, splits: Mapping[str, str]) -> dict[str, str]:
    """New path by base path for each file Git pairs by content as renamed since the base.

    Only changes that passed this check on their own are judged one at a time: the first-parent
    commits of ``CHECKED_BRANCH`` after the base, up to the last of them that ``HEAD``
    contains. A module moved in one of them and cut by more than half in a later one is still
    the same module when a release compares that branch with an older base. Everything after
    that point is one diff, which reads the index and the working tree, so a move counts once
    it is staged. Commits of the change under test are never steps: nobody checked them, and
    a move followed by a rewrite would walk an allowance to unrelated code. Neither are the
    commits of a side branch that a merge brought into ``CHECKED_BRANCH`` (#924): the merge
    base of ``HEAD`` with that branch can be one of them, and none was checked on its own.

    Args:
        root: Repository to ask.
        sha: Base commit.
        splits: For each path the change's ledger splits, the directory its pieces may fill.
    """

    def pairs(*revisions: str) -> dict[str, str]:
        fields = (
            git(root, "diff", "--name-status", "-z", "-M", "--diff-filter=R", *revisions)
            .decode()
            .split("\0")
        )
        return dict(zip(fields[1::3], fields[2::3], strict=True))

    checked: list[str] = []
    if git(root, "for-each-ref", f"refs/remotes/{CHECKED_BRANCH}"):
        log = git(root, "rev-list", "--first-parent", "--reverse", f"{sha}..{CHECKED_BRANCH}")
        ahead = set(git(root, "rev-list", f"{sha}..HEAD").decode().split())
        checked = list(takewhile(ahead.__contains__, log.decode().split()))
    marks = [sha, *checked]
    return compose([*starmap(pairs, pairwise(marks)), pairs(marks[-1])], splits)


def unpaired(root: Path, before: Entries, after: Entries, refusal: str) -> str:
    """A hint for a refused new finding that a file gone from the tree also had in the base."""
    gone = {(rule, symbol) for path, rule, symbol in before if not (root / path).exists()}
    new = any(key not in before and key[1:] in gone for key in after)
    if not (new and refusal.startswith("new debt")):
        return ""
    return (
        "\nA base file with the same finding is gone. If the module moved, stage the move "
        "(git mv, or git add both paths): Git pairs only files in the index, and only when the "
        "new file keeps at least half of the old one. A leaf of a split names the old module "
        "in the fifth field."
    )
