"""Compare freshly generated architecture reports with the ledger and an immutable base."""

import argparse
import hashlib
import json
import shutil
import subprocess  # ruff: ignore[suspicious-subprocess-import]  # read local Git objects
import sys
from collections.abc import Callable, Collection
from pathlib import Path

from archcheck import Violation, constants
from archcheck.constants import CANDIDATE, CHECKER, DEBT, DEBT_SHARDS, PINNED_DEBT_LIMITS
from archcheck.debt import (
    Entries,
    Transfers,
    check_changes,
    check_snapshot,
    delta,
    measure,
    parse_ledger,
    render,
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


def initial_tuples(existing: set[str], actual: Entries, transfers: Transfers) -> Entries:
    """Admit only the reviewed tuple rows when the base predates their checker."""
    checker = CHECKER.parent / "archcheck/_builder_tuples.py"
    if checker.as_posix() in existing:
        return {}
    rows = {key: value for key, value in actual.items() if key[1] == "builder-tuple"}
    digest = hashlib.sha256(render(rows, transfers).encode()).hexdigest()
    return rows if digest == constants.INITIAL_TUPLES else {}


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
    before, previous = ledger(existing, lambda name: git(root, "show", f"{sha}:{name}"), flat=True)
    check_changes(
        initial_tuples(existing, actual, transfers) | before, previous, actual, transfers, existing
    )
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
