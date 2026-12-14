"""Compare freshly generated architecture reports with the ledger and an immutable base."""

import argparse
import json
import sys
from collections.abc import Callable, Collection, Iterable
from itertools import pairwise, starmap
from pathlib import Path, PurePosixPath

from archcheck import Violation, constants
from archcheck.constants import (
    ADOPTABLE_RULES,
    ADOPTED,
    CANDIDATE,
    CHECKED_BRANCH,
    CHECKER,
    DEBT,
    DEBT_SHARDS,
    DIRECTORY_RULES,
    PINNED_DEBT_LIMITS,
)
from archcheck.debt import (
    Entries,
    Transfers,
    check_changes,
    check_snapshot,
    delta,
    join,
    measure,
    parse_ledger,
    split,
)
from local_git import git


def ledger(
    names: Collection[str], read: Callable[[str], str], *, flat: bool
) -> tuple[Entries, Transfers]:
    """Read the shards among the given repository paths, or the flat file of an older base."""
    folder = f"{DEBT_SHARDS.as_posix()}/"
    shards = {n.removeprefix(folder): read(n) for n in names if n.startswith(folder)}
    if DEBT.as_posix() not in names:
        return join(shards)
    if shards or not flat:
        message = f"unexpected flat ledger {DEBT}"
        raise ValueError(message)
    return parse_ledger(read(DEBT.as_posix()))


def adopted(
    root: Path,
    existing: set[str],
    before: Entries,
    show: Callable[[str], str],
    moved: dict[str, str],
) -> Entries:
    """Stand in for a base that predates a rule with the rows reviewed when it was added.

    ``adopted/<rule>.tsv`` holds those rows. For each list the base lacks, the ratchet treats
    its rows like recorded debt: each can shrink or go, none can grow and no other row of the
    rule can appear. The file is named after the rule, so renaming the module that implements
    it changes nothing. A list for a rule outside ``ADOPTABLE_RULES``, or for one the base
    ledger already records, is refused: it would admit new debt under an old rule.

    A list the base already has admits nothing, and it is still read: no row may be added to
    it or raised, because a later base without the file takes it as reviewed. The base's list
    is read at the paths in ``moved``, so a row that follows its renamed module is the same
    row. A list can be deleted only together with its rule's name, so bringing it back takes
    a visible change.
    """
    recorded = {rule for _, rule, _ in before}
    reviewed: Entries = {}
    lists = {file.stem: file for file in sorted((root / ADOPTED).glob("*.tsv"))}
    for rule in sorted(ADOPTABLE_RULES - lists.keys()):
        if (gone := (ADOPTED / f"{rule}.tsv").as_posix()) in existing:
            message = f"{gone} is deleted: remove {rule} from ADOPTABLE_RULES in the same change"
            raise ValueError(message)
    for rule, file in lists.items():
        name = file.relative_to(root).as_posix()
        if name not in existing and (rule not in ADOPTABLE_RULES or rule in recorded):
            message = f"{name} adopts a rule the base already enforces"
            raise ValueError(message)
        rows, origins = parse_ledger(file.read_bytes().decode())
        if origins or {listed for _, listed, _ in rows} - {rule}:
            message = f"{name} lists only {rule} rows, without transfers"
            raise ValueError(message)
        if name not in existing:
            reviewed |= rows
            continue
        listed, _ = follow_renames(parse_ledger(show(name))[0], {}, moved)
        for key, value in rows.items():
            if value > listed.get(key, 0):
                message = f"{name} raises {key} above the list in the base"
                raise ValueError(message)
    return reviewed


def compose(steps: Iterable[dict[str, str]], splits: Collection[str]) -> dict[str, str]:
    """Chain the renames of successive changes into one map from the first paths to the last.

    A pair whose new path lies under the old module's package can be a split or the whole
    module moving into its own package, and Git cannot tell which. The change's ledger says:
    when a row names the old path in its fifth field, the pair is a split and ends the chain
    at the old path. Otherwise it is followed like any rename. Neither reading admits debt:
    a followed module cannot grow and gives nothing to other files, and a split must shrink.

    Args:
        steps: New path by old path for each change, oldest first.
        splits: Paths the checked ledger names as the origin of a split.

    Returns:
        Current path by the path each file had before the first change.
    """
    current: dict[str, str] = {}
    for step in steps:
        first = {now: origin for origin, now in current.items()}
        for old, new in step.items():
            leaf = PurePosixPath(new).is_relative_to(PurePosixPath(old).with_suffix(""))
            if not (leaf and old in splits):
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


def renames(root: Path, sha: str, splits: Collection[str]) -> dict[str, str]:
    """New path by base path for each file Git pairs by content as renamed since the base.

    Only changes that passed this check on their own are judged one at a time: the first-parent
    history of ``CHECKED_BRANCH`` from the base up to where ``HEAD`` left it. A module moved in
    one of them and cut by more than half in a later one is still the same module when a
    release compares that branch with an older base. Everything after that point is one diff,
    which reads the index and the working tree, so a move counts once it is staged. Commits
    of the change under test are never steps: nobody checked them, and a move followed by a
    rewrite would walk an allowance to unrelated code.

    Args:
        root: Repository to ask.
        sha: Base commit.
        splits: Paths the change's ledger names as the origin of a split.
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
        tip = git(root, "merge-base", "HEAD", CHECKED_BRANCH).decode().strip()
        log = git(root, "rev-list", "--first-parent", "--reverse", f"{sha}..{tip}")
        checked = log.decode().split()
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


def verify(root: Path, base: str | None) -> None:
    if (
        PINNED_DEBT_LIMITS["module-size"] != constants.MAX_LINES
        or constants.DEBT_LIMITS != PINNED_DEBT_LIMITS
    ):
        message = f"Architecture policy requires {PINNED_DEBT_LIMITS}"
        raise ValueError(message)
    findings = []
    for language in ("python", "web"):
        report = root / "reports" / f"architecture-{language}.json"
        data = json.loads(report.read_text(encoding="utf-8"))
        findings.extend(Violation(**row) for row in data["diagnostics"])
    actual = measure(findings)
    files = [root / DEBT, *(root / DEBT_SHARDS).rglob("*")]
    present = {file.relative_to(root).as_posix() for file in files if file.is_file()}
    recorded, transfers = ledger(
        present, lambda name: (root / name).read_bytes().decode(), flat=False
    )
    (root / CANDIDATE).mkdir(exist_ok=True)
    for name, text in split(actual, transfers).items():
        (root / CANDIDATE / name).write_text(text, encoding="utf-8")
    check_snapshot(actual, recorded)
    if base is None:
        return
    if not base.strip():
        message = "Missing base revision"
        raise ValueError(message)
    sha = git(root, "rev-parse", "--verify", "--end-of-options", f"{base}^{{commit}}").decode()
    sha = sha.strip()
    existing = set(git(root, "ls-tree", "-r", "-z", "--name-only", sha).decode().split("\0"))
    if CHECKER.as_posix() not in existing:
        sys.stdout.write(f"No checker at {sha}. Verified the initial {len(actual)} findings.\n")
        return

    def show(name: str) -> str:
        return git(root, "show", f"{sha}:{name}").decode()

    before, previous = ledger(existing, show, flat=True)
    moved = renames(root, sha, set(transfers.values()))
    before, previous = follow_renames(before, previous, moved)
    try:
        check_changes(
            adopted(root, existing, before, show, moved) | before,
            previous,
            actual,
            transfers,
            existing,
        )
    except ValueError as error:
        message = f"{error}{unpaired(root, before, actual, str(error))}"
        raise ValueError(message) from None
    changed = delta(before, previous, actual, transfers)
    sys.stdout.write(
        "".join(f"{line}\n" for line in changed)
        + f"Compared {len(before)} base findings owing {sum(before.values())} at {sha} "
        f"with {len(actual)} owing {sum(actual.values())} now. {len(changed)} rows changed.\n"
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", help="Base revision. Omit only for an offline snapshot check.")
    args = parser.parse_args()
    try:
        verify(Path.cwd(), args.base)
    except (ValueError, RuntimeError, OSError) as exc:
        sys.stderr.write(f"{exc}\nReview {CANDIDATE}/ against {DEBT_SHARDS}/.\n")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
