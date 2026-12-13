"""Prove that the commits between two revisions only moved top-level statements."""

import argparse
import json
import shutil
import subprocess  # ruff: ignore[suspicious-subprocess-import]  # read local Git objects
import sys
import tarfile
from dataclasses import asdict
from io import BytesIO
from pathlib import Path
from typing import Any

from moveproof import prove
from moveproof.constants import SOURCES, VERDICT


def git(root: Path, *args: str) -> bytes:
    """Read Git output as it is.

    Args:
        root: The repository.
        *args: The Git command.

    Returns:
        Its standard output.

    Raises:
        RuntimeError: Git is missing or the command failed.
    """
    binary = shutil.which("git")
    if not binary:
        message = "git is required to compare revisions"
        raise RuntimeError(message)
    result = subprocess.run(  # ruff: ignore[subprocess-without-shell-equals-true]  # no shell
        [binary, *args], cwd=root, capture_output=True, check=False
    )
    if result.returncode:
        message = f"git {' '.join(args)}: {result.stderr.decode()}"
        raise RuntimeError(message)
    return result.stdout


def snapshot(root: Path, sha: str) -> dict[str, str]:
    """Read the covered sources of one commit without touching the checkout.

    Args:
        root: The repository.
        sha: Full commit ID.

    Returns:
        Source by repository path.
    """
    archive = git(root, "archive", sha, "--", SOURCES)
    sources = {}
    with tarfile.open(fileobj=BytesIO(archive)) as tar:
        for member in tar:
            if file := tar.extractfile(member):
                sources[member.name] = file.read().decode()
    return sources


def compare(root: Path, base: str, head: str) -> dict[str, Any]:
    """Prove the change from the merge base of two revisions to the newer one.

    Args:
        root: The repository.
        base: Revision the change started from.
        head: Committed revision to prove.

    Returns:
        The machine-readable verdict: both commits, the answer, the moves, the discrepancies
        and the changed files the comparison does not cover.
    """
    head = git(root, "rev-parse", "--verify", "--end-of-options", f"{head}^{{commit}}").decode()
    head = head.strip()
    base = git(root, "merge-base", "--end-of-options", base, head).decode().strip()
    before, after = snapshot(root, base), snapshot(root, head)
    touched = git(root, "diff", "--name-only", "--no-renames", "-z", base, head).decode()
    verdict = prove(before, after)
    return {
        "base": base,
        "head": head,
        "mechanical": verdict.mechanical,
        **asdict(verdict),
        "unchecked": sorted(set(filter(None, touched.split("\0"))) - before.keys() - after.keys()),
    }


def render(result: dict[str, Any]) -> str:
    """Print every discrepancy with its evidence, as one text to review.

    Args:
        result: The verdict from ``compare``.

    Returns:
        A summary, the findings and the answer on the last line.
    """
    found = result["discrepancies"]
    lines = [
        f"Compared {result['base']} with {result['head']}.",
        f"{result['compared']} statements unchanged, {len(result['moved'])} of them moved.",
    ]
    for finding in found:
        lines += [f"{finding['kind']} {finding['name']}: {finding['base']} -> {finding['head']}"]
        lines += [f"    {line}" for line in finding["detail"].splitlines()]
    covered = SOURCES.partition(")")[2]
    lines += [f"{len(result['unchecked'])} changed files outside {covered} not compared."]
    answer = (
        "yes" if not found else f"no, {len(found)} discrepanc{'y' if len(found) == 1 else 'ies'}"
    )
    return "\n".join([*lines, f"Pure move: {answer}. Verdict in {VERDICT}"])


def main(argv: list[str] | None = None) -> int:
    """Write the verdict for the revisions on the command line.

    Args:
        argv: Command line, for tests.

    Returns:
        Zero for a pure move, one for anything else, two when the comparison could not run.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", required=True, help="Revision the change started from.")
    parser.add_argument("--head", default="HEAD", help="Committed revision to prove.")
    args = parser.parse_args(argv)
    root = Path.cwd()
    try:
        result = compare(root, args.base, args.head)
    except (RuntimeError, SyntaxError, ValueError) as exc:
        sys.stderr.write(f"Could not compare {args.base} with {args.head}: {exc}\n")
        return 2
    (root / VERDICT).parent.mkdir(parents=True, exist_ok=True)
    (root / VERDICT).write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    sys.stdout.write(render(result) + "\n")
    return int(not result["mechanical"])


if __name__ == "__main__":
    sys.exit(main())
