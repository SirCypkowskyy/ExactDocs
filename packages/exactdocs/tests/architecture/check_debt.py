"""Compare freshly generated architecture reports with the ledger and an immutable base."""

import argparse
import json
import shutil
import subprocess  # ruff: ignore[suspicious-subprocess-import]  # read local Git objects
import sys
from pathlib import Path

from archcheck import Violation, constants
from archcheck.constants import CANDIDATE, CHECKER, DEBT
from archcheck.debt import check_changes, check_snapshot, measure, parse_ledger, render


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


def verify(root: Path, base: str | None) -> None:
    if constants.MAX_LINES != 300 or constants.DEBT_LIMITS != {
        "module-size": 300,
        "builder-inputs": 15,
        "builder-origins": 15,
    }:
        message = "Architecture policy requires 300 physical lines and builder limits of 15"
        raise ValueError(message)
    reports = root / "reports"
    findings = []
    for language in ("python", "web"):
        report = reports / f"architecture-{language}.json"
        data = json.loads(report.read_text(encoding="utf-8"))
        findings.extend(Violation(**row) for row in data["diagnostics"])
    actual = measure(findings)
    recorded, transfers = parse_ledger((root / DEBT).read_bytes().decode())
    candidate = root / CANDIDATE
    candidate.write_text(render(actual, transfers), encoding="utf-8")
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
    before, previous = parse_ledger(git(root, "show", f"{sha}:{DEBT.as_posix()}"))
    check_changes(before, previous, actual, transfers, existing)
    sys.stdout.write(f"Compared {len(before)} base findings at {sha} with {len(actual)} now.\n")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", help="Base revision. Omit only for an offline snapshot check.")
    args = parser.parse_args()
    try:
        verify(Path.cwd(), args.base)
    except (ValueError, RuntimeError, OSError) as exc:
        sys.stderr.write(f"{exc}\nReview {CANDIDATE} against {DEBT}.\n")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
