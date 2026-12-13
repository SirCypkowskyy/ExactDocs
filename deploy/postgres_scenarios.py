"""The PostgreSQL scenarios CI runs when a change touches ``packages/`` (#860, ci.yml `postgres`).

    postgres_scenarios.py                  the feature files, one per line
    postgres_scenarios.py --check <dir>    fail unless behave's JUnit reports in <dir> hold
                                           exactly the expected passed scenarios

Twelve scenarios need only ParadeDB: those tagged ``@postgres`` and not ``@pgbouncer`` in the
files of ``EXPECTED`` (docs/decisions/postgres-on-prs.md). behave exits 0 when a scenario is
skipped, so the check counts them: a skipped, failed or missing scenario fails, and so does one
added to these files until its file's number here is raised. Stdlib only.
"""

import argparse
import re
import sys
from pathlib import Path

FEATURES = "packages/exactdocs/features"
EXPECTED = {"postgres": 7, "pgvector": 2, "move_to_postgresql": 2, "pooler": 1}
"""Passed scenarios per feature file with ``--tags='@postgres and not @pgbouncer'``."""
CASE_STATUS = re.compile(r'<testcase\b[^>]*\bstatus="([^"]*)"')


def problems(junit: Path) -> list[str]:
    """Compare behave's reports (``TESTS-<feature>.xml``) with ``EXPECTED``.

    Returns:
        One line per feature file whose scenarios are not all there and passed.
    """
    found = []
    for feature, expected in EXPECTED.items():
        report = junit / f"TESTS-{feature}.xml"
        if not report.is_file():
            found.append(f"{feature}.feature: no report {report}")
            continue
        statuses = CASE_STATUS.findall(report.read_text(encoding="utf-8"))
        if statuses != ["passed"] * expected:
            found.append(f"{feature}.feature: expected {expected} passed scenarios, got {statuses}")
    return found


def main(argv: list[str] | None = None) -> int:
    """Print the feature files, or check the reports (``--check``).

    Returns:
        The exit status.
    """
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--check", type=Path, help="behave's JUnit directory to check")
    args = parser.parse_args(argv)
    if args.check is None:
        print("\n".join(f"{FEATURES}/{feature}.feature" for feature in EXPECTED))
        return 0
    found = problems(args.check)
    for line in found:
        print(f"::error::{line}")
    if not found:
        print(f"{sum(EXPECTED.values())} PostgreSQL scenarios passed, none skipped")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
