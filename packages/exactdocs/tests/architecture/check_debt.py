"""Compare freshly generated architecture reports with the ledger and an immutable base."""

import argparse
import json
import shutil
import subprocess  # ruff: ignore[suspicious-subprocess-import]  # read local Git objects
import sys
from collections.abc import Callable, Collection
from itertools import starmap
from pathlib import Path

from archcheck import Violation, constants
from archcheck.constants import (
    ADOPTABLE_RULES,
    ADOPTED,
    CANDIDATE,
    CHECKER,
    DEBT,
    DEBT_SHARDS,
    PINNED_DEBT_LIMITS,
)
from archcheck.debt import (
    Entries,
    Transfers,
    check_changes,
    check_snapshot,
    compose,
    delta,
    follow_renames,
    measure,
    parse_ledger,
)
from archcheck.shards import join, split


def git(root: Path, *args: str) -> str:
    """Read Git output without stripping the ledger's final newline."""
    binary = shutil.which("git")
    if not binary:
        message = "git is required to compare architecture debt"
        raise RuntimeError(message)
    result = subprocess.run(  # ruff: ignore[subprocess-without-shell-equals-true]  # no shell
        [binary, *args], cwd=root, capture_output=True, check=False
    )
    if result.returncode:
        message = f"git {' '.join(args)}: {result.stderr.decode()}"
        raise RuntimeError(message)
    return result.stdout.decode()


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


def history(root: Path, sha: str) -> list[tuple[str, str]]:
    """The changes that lead from the base to ``HEAD``, oldest first, as parent and commit.

    They follow first parents, so a squashed or merged pull request is one change. Where the
    oldest change is a merge that brings in a side branch, as the tree CI tests is, that
    branch's own changes come first and the merge is compared with the branch.
    """
    steps: list[tuple[str, str]] = []
    tip = "HEAD"
    while True:
        log = git(root, "rev-list", "--first-parent", "--parents", f"{sha}..{tip}")
        rows = [row.split() for row in reversed(log.splitlines())]
        if not rows or len(rows[0]) == 1:
            return [*((row[1], row[0]) for row in rows[1:]), *steps]
        commit, first, *others = rows[0]
        side = [other for other in others if git(root, "rev-list", "-1", other, f"^{sha}")]
        steps = [(side[0] if side else first, commit), *((r[1], r[0]) for r in rows[1:]), *steps]
        if not side:
            return steps
        tip = side[0]


def renames(root: Path, sha: str) -> dict[str, str]:
    """New path by base path for each file Git pairs by content as renamed since the base.

    Git judges one change at a time, because each change passed this check on its own: a
    module moved in one change and cut by more than half in a later one is still the same
    module, though a single diff from the base would no longer pair the two files. The last
    step reads the index and the working tree, so a move counts once it is staged. A file
    the steps do not account for is paired by the diff from the base itself.
    """

    def pairs(*revisions: str) -> dict[str, str]:
        fields = git(
            root, "diff", "--name-status", "-z", "-M", "--diff-filter=R", *revisions
        ).split("\0")
        return dict(zip(fields[1::3], fields[2::3], strict=True))

    steps = history(root, sha)
    chained = compose([*starmap(pairs, steps), pairs("HEAD")])
    taken = set(chained.values())
    direct = {old: new for old, new in compose([pairs(sha)]).items() if new not in taken}
    return direct | chained


def unpaired(root: Path, before: Entries, after: Entries, refusal: str) -> str:
    """A hint for a refused new finding that a file gone from the tree also had in the base."""
    gone = {(rule, symbol) for path, rule, symbol in before if not (root / path).exists()}
    new = any(key not in before and key[1:] in gone for key in after)
    if not (new and refusal.startswith("new debt")):
        return ""
    return (
        "\nA base file with the same finding is gone. If the module moved, stage the move "
        "(git mv, or git add both paths): Git pairs only files in the index, and only when the "
        "new file keeps at least half of the old one. A module moved into its own package "
        "(x.py to x/leaf.py) is a split: name the old path in the fifth field."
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
    sha = git(root, "rev-parse", "--verify", "--end-of-options", f"{base}^{{commit}}").strip()
    existing = set(git(root, "ls-tree", "-r", "-z", "--name-only", sha).split("\0"))
    if CHECKER.as_posix() not in existing:
        sys.stdout.write(f"No checker at {sha}. Verified the initial {len(actual)} findings.\n")
        return

    def show(name: str) -> str:
        return git(root, "show", f"{sha}:{name}")

    before, previous = ledger(existing, show, flat=True)
    moved = renames(root, sha)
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
