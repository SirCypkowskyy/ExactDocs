"""Prove that the commits between two revisions only moved top-level statements."""

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path, PurePosixPath

from local_git import git
from moveproof import Report, prove
from moveproof.constants import SOURCE_TREES, SOURCES, SYMLINK, VERDICT


def snapshot(root: Path, sha: str) -> dict[str, str]:
    """Read the covered sources of one commit from its tree, whatever the checkout holds.

    Args:
        root: The repository.
        sha: Full commit ID.

    Returns:
        Source by repository path.

    Raises:
        ValueError: A covered path is not a file, or a symbolic link stands among the sources.
    """
    blobs = {}
    for entry in filter(None, git(root, "ls-tree", "-r", "-z", sha).decode().split("\0")):
        (mode, kind, blob), path = entry.partition("\t")[0].split(" "), entry.partition("\t")[2]
        covered = PurePosixPath(path).full_match(SOURCES)
        linked = mode == SYMLINK and PurePosixPath(path).full_match(SOURCE_TREES)
        if linked or (covered and kind != "blob"):
            message = f"{path} at {sha} is a symbolic link or not a file"
            raise ValueError(message)
        if covered:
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
    verdict = prove(before, after)
    if verdict.mechanical and not verdict.compared:
        message = f"no statement under {SOURCES} is in a changed module, so nothing was proved"
        raise ValueError(message)
    return Report(base=base, head=head, verdict=verdict, unchecked=tuple(unchecked))


def render(report: Report) -> str:
    """Print every discrepancy with its evidence, as one text to review.

    Args:
        report: The result of ``compare``.

    Returns:
        A summary, the findings, the files left out and the answer on the last line.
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
    answer = "yes" if not count else f"no, {count} discrepanc{'y' if count == 1 else 'ies'}"
    return "\n".join([*lines, f"Pure move: {answer}. Verdict in {VERDICT}"])


def main(argv: list[str] | None = None) -> int:
    """Write the verdict for the revisions on the command line.

    Args:
        argv: Command line, for tests.

    Returns:
        Zero for a pure move, one for anything else, two when the comparison could not run.
        Only a comparison that ran leaves a verdict file.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", required=True, help="Revision the change started from.")
    parser.add_argument("--head", default="HEAD", help="Committed revision to prove.")
    args = parser.parse_args(argv)
    target = Path.cwd() / VERDICT
    target.unlink(missing_ok=True)
    try:
        report = compare(Path.cwd(), args.base, args.head)
    except (RuntimeError, SyntaxError, ValueError) as exc:
        sys.stderr.write(f"Could not compare {args.base} with {args.head}: {exc}\n")
        return 2
    verdict = report.verdict
    result = {
        "base": report.base,
        "head": report.head,
        "mechanical": verdict.mechanical,
        **asdict(verdict),
        "unchecked": report.unchecked,
    }
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    sys.stdout.write(render(report) + "\n")
    return int(not verdict.mechanical)


if __name__ == "__main__":
    sys.exit(main())
