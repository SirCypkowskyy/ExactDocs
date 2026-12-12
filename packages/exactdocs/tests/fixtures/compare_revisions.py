"""Compare two local, trusted commits using one workload and one set of dependencies."""

import argparse
import json
import os
import subprocess  # ruff: ignore[suspicious-subprocess-import]  # isolate each revision
import sys
import tarfile
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from fixture_repo import build, git, git_bytes

FIXTURES = Path(__file__).resolve().parent
PACKAGE = FIXTURES.parents[1]
ROOT = PACKAGE.parents[1]


def differences(before: Any, after: Any, path: str = "") -> list[str]:
    """Describe every changed JSON field, keeping array order and exact scalar types."""
    changes: list[str] = []
    if isinstance(before, dict) and isinstance(after, dict):
        for key in sorted(before.keys() | after.keys()):
            field = f"{path}.{key}" if path else key
            if key not in after:
                changes.append(f"{field}: removed")
            elif key not in before:
                changes.append(f"{field}: added")
            else:
                changes.extend(differences(before[key], after[key], field))
    elif isinstance(before, list) and isinstance(after, list):
        if len(before) != len(after):
            changes.append(f"{path}: {len(before)} -> {len(after)} items")
        for index, (left, right) in enumerate(zip(before, after, strict=False)):
            changes.extend(differences(left, right, f"{path}[{index}]"))
    elif type(before) is not type(after) or before != after:
        changes.append(f"{path}: {before!r} -> {after!r}")
    return changes


def commit(ref: str) -> str:
    return git("rev-parse", "--verify", "--end-of-options", f"{ref}^{{commit}}", cwd=ROOT)


def snapshot(sha: str, dest: Path, repo: Path) -> dict[str, Any]:
    """Run application sources from one revision in a fresh interpreter and data directory."""
    dest.mkdir()
    archive = git_bytes(
        "archive", sha, "packages/exactdocs/src", "packages/exactdocs-kernel/src", cwd=ROOT
    )
    with tarfile.open(fileobj=BytesIO(archive)) as source:
        source.extractall(dest, filter="data")
    roots = [
        dest / "packages/exactdocs/src",
        dest / "packages/exactdocs-kernel/src",
        FIXTURES,
        PACKAGE / "evals",
    ]
    command = (
        "import sys; sys.path[:0] = sys.argv[1:5]; "
        "from archcompare.capture import capture; capture(sys.argv[5])"
    )
    subprocess.run(  # ruff: ignore[subprocess-without-shell-equals-true]  # fixed Python command
        [sys.executable, "-I", "-c", command, *roots, repo],
        env={
            "PATH": os.environ["PATH"],
            "HOME": str(dest),
            "EXACTDOCS_DATA_DIR": str(dest / "data"),
        },
        cwd=dest,
        check=True,
    )
    return json.loads((dest / "snapshot.json").read_text())


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base")
    parser.add_argument("head", nargs="?", default="HEAD")
    args = parser.parse_args()
    base, head = commit(args.base), commit(args.head)
    sys.stdout.write(f"Comparing {base} with {head}\n")

    with TemporaryDirectory() as work:
        root = Path(work).resolve()
        repo = build(root / "fixture")
        before = snapshot(base, root / "base", repo)
        after = snapshot(head, root / "head", repo)
    changes = differences(before, after)
    for change in changes[:30]:
        sys.stdout.write(change[:320] + "\n")
    rows = differences(before["queries"], after["queries"])
    sys.stdout.write(
        f"{len(before['queries'])} queries, {len(rows)} query differences, "
        f"{len(changes)} differences total\n"
    )
    return int(bool(changes))


if __name__ == "__main__":
    raise SystemExit(main())
