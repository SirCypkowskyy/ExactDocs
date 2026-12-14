"""Compare freshly generated architecture reports with the ledger and an immutable base."""

import argparse
import json
import shutil
import subprocess  # ruff: ignore[suspicious-subprocess-import]  # read local Git objects
import sys
from collections.abc import Callable, Collection
from pathlib import Path, PurePosixPath

from archcheck import Module, Violation, constants, parse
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
    delta,
    measure,
    parse_ledger,
)
from archcheck.docstrings import lost_docstrings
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


def adopted(root: Path, existing: set[str], before: Entries, show: Callable[[str], str]) -> Entries:
    """Stand in for a base that predates a rule with the rows reviewed when it was added.

    ``adopted/<rule>.tsv`` holds those rows. For each list the base lacks, the ratchet treats
    its rows like recorded debt: each can shrink or go, none can grow and no other row of the
    rule can appear. The file is named after the rule, so renaming the module that implements
    it changes nothing. A list for a rule outside ``ADOPTABLE_RULES``, or for one the base
    ledger already records, is refused: it would admit new debt under an old rule.

    A list the base already has admits nothing, and it is still read: no row may be added to
    it or raised, because a later base without the file takes it as reviewed. It can be
    deleted only together with its rule's name, so bringing it back takes a visible change.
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
        listed, _ = parse_ledger(show(name))
        for key, value in rows.items():
            if value > listed.get(key, 0):
                message = f"{name} raises {key} above the list in the base"
                raise ValueError(message)
    return reviewed


def _is_source(name: str) -> bool:
    """Tell a Python file under ``packages/<package>/src`` from tests, evals and data."""
    path = PurePosixPath(name)
    return path.suffix == ".py" and path.parts[2:3] == ("src",)


def changed_sources(root: Path, sha: str) -> tuple[list[Module], list[Module], dict[str, str]]:
    """Parse both sides of each source the change touched, from one diff against the merge base.

    The merge base keeps a docstring that the base branch added since out of the comparison.
    The head side is the working tree, like the reports. Returns the base modules, the head
    modules and the head path of each renamed file.
    """
    start = git(root, "merge-base", sha, "HEAD").strip()
    fields = git(root, "diff", "--name-status", "-M", "-z", start, "--", "packages").split("\0")
    before, after, renamed = [], [], {}
    while len(fields) > 1:
        status, old, *fields = fields
        new = fields.pop(0) if status.startswith("R") else old
        if status[0] in "MTRD" and _is_source(old):
            before.append(parse(PurePosixPath(old), git(root, "show", f"{start}:{old}")))
        if status[0] in "MTRA" and _is_source(new):
            after.append(parse(PurePosixPath(new), (root / new).read_bytes().decode()))
        if status.startswith("R"):
            renamed[old] = new
    return before, after, renamed


def check_docstrings(root: Path, sha: str) -> None:
    """Print every docstring the change shortened and fail on each one it removed."""
    docs = lost_docstrings(*changed_sources(root, sha))
    sys.stdout.write("".join(f"{item}\n" for item in docs))
    if removed := [str(item) for item in docs if item.rule == "docstring-removed"]:
        message = f"{len(removed)} docstrings removed since the merge base:\n" + "\n".join(removed)
        raise ValueError(message)


def verify(root: Path, base: str | None) -> None:
    if (
        PINNED_DEBT_LIMITS["module-size"] != constants.MAX_LINES
        or constants.DEBT_LIMITS != PINNED_DEBT_LIMITS
    ):
        message = f"Architecture policy requires {PINNED_DEBT_LIMITS}"
        raise ValueError(message)
    reports = root / "reports"
    findings = []
    for language in ("python", "web"):
        report = reports / f"architecture-{language}.json"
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
    check_changes(
        adopted(root, existing, before, show) | before, previous, actual, transfers, existing
    )
    changed = delta(before, previous, actual, transfers)
    sys.stdout.write(
        "".join(f"{line}\n" for line in changed)
        + f"Compared {len(before)} base findings owing {sum(before.values())} at {sha} "
        f"with {len(actual)} owing {sum(actual.values())} now. {len(changed)} rows changed.\n"
    )
    check_docstrings(root, sha)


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
