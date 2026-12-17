"""Compare two local, trusted commits using one workload and one set of dependencies."""

import argparse
import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from archcompare import differences
from archcompare.constants import ALLOWANCE, LINE_WIDTH
from archcompare.diff import allowance, changed_lines, permits
from archcompare.snapshot import approval, commit, extract, pair
from fixture_repo import build


def main() -> int:
    """Compare two committed trees.

    Returns:
        Zero for a match or a declared change, one otherwise.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base")
    parser.add_argument("head", nargs="?", default="HEAD")
    args = parser.parse_args()
    base, head = commit(args.base), commit(args.head)
    sys.stdout.write(f"Comparing {base} with {head}\n")
    sys.stdout.flush()
    with TemporaryDirectory() as work:
        root = Path(work).resolve()
        before, after = pair(
            extract(base, root / "base"), extract(head, root / "head"), build(root / "fixture")
        )
    for revision, result in [(base, before), (head, after)]:
        if "probe_error" in result:
            sys.stderr.write(f"{revision} probe import failed: {result['probe_error']}\n")
    if "probe_error" in before or "probe_error" in after:
        return 1
    changes = differences(before, after)
    for change in differences(before, after, show=changed_lines)[:30]:
        # A diff already holds only the changed lines. Added and removed JSON stays cut.
        sys.stdout.write((change if "\n" in change else change[:LINE_WIDTH]) + "\n")
    query_changes = sum(change.startswith("queries.") for change in changes)
    sys.stdout.write(
        f"{len(before['queries'])} queries, {query_changes} query differences, "
        f"{len(changes)} differences total\n"
    )
    if permits(changes, approval(base), approval(head)):
        return 0
    if changes:
        sys.stderr.write(f"Only for an intentional change, explain it in {ALLOWANCE}\n")
        sys.stderr.write(json.dumps(allowance(changes), indent=2) + "\n")
    else:
        sys.stderr.write(f"Unnecessary approval in {ALLOWANCE}\n")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
