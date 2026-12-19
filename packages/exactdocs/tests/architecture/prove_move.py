"""Look for anything a move of top-level statements would not do between two revisions."""

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path, PurePosixPath

from local_git import git
from moveproof import Report, prove
from moveproof.constants import IMPORTABLE, SOURCE_TREES, SOURCES, SYMLINK, VERDICT


def snapshot(root: Path, sha: str) -> dict[str, str]:
    """Read the covered sources of one commit from its tree, whatever the checkout holds.

    Args:
        root: The repository.
        sha: Full commit ID.

    Returns:
        Source by repository path.

    Raises:
        ValueError: Something below the source roots is not a regular file, or is a file
            Python would load in place of a source.
    """
    blobs = {}
    for entry in filter(None, git(root, "ls-tree", "-r", "-z", sha).decode().split("\0")):
        (mode, kind, blob), path = entry.partition("\t")[0].split(" "), entry.partition("\t")[2]
        inside = PurePosixPath(path).full_match(SOURCE_TREES)
        opaque = mode == SYMLINK or kind != "blob" or PurePosixPath(path).suffix in IMPORTABLE
        if inside and opaque:
            message = f"{path} at {sha} is a link, a submodule or a compiled module"
            raise ValueError(message)
        if PurePosixPath(path).full_match(SOURCES):
            blobs[path] = blob
    data = git(root, "cat-file", "--batch", stdin="\n".join(blobs.values()).encode())
    sources, start = {}, 0
    for path in blobs:
        end = data.index(b"\n", start)
        size = int(data[start:end].split()[2])
        sources[path] = data[end + 1 : end + 1 + size].decode()
        start = end + size + 2
    return sources


def compare(root: Path, base: str, head: str) -> Report:
    """Prove the change from the merge base of two revisions to the newer one.

    Args:
        root: The repository.
        base: Revision the change started from.
        head: Committed revision to prove.

    Returns:
        The verdict for both commits and the changed files it does not cover.

    Raises:
        ValueError: There is nothing between the revisions to prove, or nothing to compare.
    """
    head = git(root, "rev-parse", "--verify", "--end-of-options", f"{head}^{{commit}}").decode()
    head = head.strip()
    base = git(root, "merge-base", "--end-of-options", base, head).decode().strip()
    if base == head:
        message = f"{head} is not ahead of the base, so there is no change to prove"
        raise ValueError(message)
    before, after = snapshot(root, base), snapshot(root, head)
    touched = git(root, "diff", "--name-only", "--no-renames", "-z", base, head).decode()
    unchecked = sorted(set(filter(None, touched.split("\0"))) - before.keys() - after.keys())
    if missed := [path for path in unchecked if PurePosixPath(path).full_match(SOURCES)]:
        message = f"covered sources that could not be read: {', '.join(missed)}"
        raise ValueError(message)
    listed = git(root, "diff", "-M", "--diff-filter=R", "--name-status", "-z", base, head)
    names = listed.decode().split("\0")
    verdict = prove(before, after, dict(zip(names[1::3], names[2::3], strict=False)))
    if verdict.passed and not verdict.compared:
        message = f"no statement under {SOURCES} is in a changed module, so nothing was proved"
        raise ValueError(message)
    return Report(base=base, head=head, verdict=verdict, unchecked=tuple(unchecked))


def render(report: Report) -> str:
    """Print every discrepancy with its evidence, as one text to review.

    Args:
        report: The result of ``compare``.

    Returns:
        A summary, the findings, the files left out and the count on the last line.
    """
    verdict = report.verdict
    lines = [
        f"Compared {report.base} with {report.head}.",
        f"{verdict.compared} statements unchanged, {len(verdict.moved)} of them moved.",
    ]
    for finding in verdict.discrepancies:
        lines += [f"{finding.kind} {finding.name}: {finding.base or '-'} -> {finding.head or '-'}"]
        lines += [f"    {line}" for line in finding.detail.splitlines()]
    lines += [f"{len(report.unchecked)} changed files outside {SOURCES} not compared:"]
    lines += [f"    {path}" for path in report.unchecked]
    count = len(verdict.discrepancies)
    answer = f"{count or 'No'} move discrepanc{'y' if count == 1 else 'ies'} found"
    return "\n".join([*lines, f"{answer}. Verdict in {VERDICT}"])


def main(argv: list[str] | None = None) -> int:
    """Write the verdict for the revisions on the command line.

    Args:
        argv: Command line, for tests.

    Returns:
        Zero when nothing was found, one for a discrepancy, two when the comparison could
        not run or failed. Only a comparison that ran leaves a verdict file.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", required=True, help="Revision the change started from.")
    parser.add_argument("--head", default="HEAD", help="Committed revision to prove.")
    args = parser.parse_args(argv)
    target = Path.cwd() / VERDICT
    target.unlink(missing_ok=True)
    try:
        report = compare(Path.cwd(), args.base, args.head)
    except Exception as exc:  # ruff: ignore[catch-exception-or-base-exception] - a failed proof is never a pass
        reason = f"{type(exc).__name__}: {exc}"
        sys.stderr.write(f"Could not compare {args.base} with {args.head}: {reason}\n")
        return 2
    verdict = report.verdict
    result = {
        "base": report.base,
        "head": report.head,
        "passed": verdict.passed,
        **asdict(verdict),
        "unchecked": report.unchecked,
    }
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    sys.stdout.write(render(report) + "\n")
    return int(not verdict.passed)


if __name__ == "__main__":
    sys.exit(main())
