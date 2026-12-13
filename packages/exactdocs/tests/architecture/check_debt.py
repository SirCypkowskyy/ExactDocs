"""Compare freshly generated architecture reports with the ledger and an immutable base."""

import argparse
import json
import sys
from pathlib import Path

from archcheck import Violation
from archcheck.constants import DEBT, SEED_BASES, SEED_BLOB
from archcheck.debt import check_changes, check_snapshot, measure, parse_ledger, render
from fixture_repo import git, git_bytes


def verify(root: Path, base: str | None) -> None:
    reports = root / "reports"
    findings = []
    for language in ("python", "web"):
        report = reports / f"architecture-{language}.json"
        data = json.loads(report.read_text(encoding="utf-8"))
        findings.extend(Violation(**row) for row in data["diagnostics"])
    actual = measure(findings)
    recorded, transfers = parse_ledger((root / DEBT).read_bytes().decode())
    candidate = reports / "debt.tsv"
    candidate.write_text(render(actual, transfers), encoding="utf-8")
    check_snapshot(actual, recorded)
    if base is None:
        return
    if not base.strip():
        message = "Missing base revision"
        raise ValueError(message)
    sha = git("rev-parse", "--verify", "--end-of-options", f"{base}^{{commit}}", cwd=root)
    existing = set(git("ls-tree", "-r", "-z", "--name-only", sha, cwd=root).split("\0"))
    if sha in SEED_BASES:
        raw = git_bytes("cat-file", "blob", SEED_BLOB, cwd=root)
    else:
        raw = git_bytes("show", f"{sha}:{DEBT}", cwd=root)
    before, previous = parse_ledger(raw.decode())
    check_changes(before, previous, actual, transfers, existing)
    sys.stdout.write(f"Compared {len(before)} base findings at {sha} with {len(actual)} now.\n")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", help="Base revision. Omit only for an offline snapshot check.")
    args = parser.parse_args()
    try:
        verify(Path.cwd(), args.base)
    except (ValueError, RuntimeError, OSError) as exc:
        sys.stderr.write(f"{exc}\nReview reports/debt.tsv against {DEBT}.\n")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
