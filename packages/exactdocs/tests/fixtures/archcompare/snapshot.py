"""Extract and execute committed revisions without changing the checkout."""

import json
import os
import subprocess  # ruff: ignore[suspicious-subprocess-import]  # isolate each revision
import sys
import tarfile
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from pathlib import Path
from typing import Any

from archcompare.constants import ALLOWANCE, FIXTURES, PACKAGE, ROOT, SNAPSHOT
from fixture_repo import git, git_bytes


def commit(ref: str) -> str:
    """Resolve a local reference before passing it to archive.

    Args:
        ref: Local Git revision.

    Returns:
        Full commit ID.
    """
    return git("rev-parse", "--verify", "--end-of-options", f"{ref}^{{commit}}", cwd=ROOT)


def approval(sha: str) -> object:
    """Read only the declaration committed in this revision.

    Args:
        sha: Full commit ID.

    Returns:
        Parsed declaration or None if absent.
    """
    if not git("ls-tree", sha, "--", ALLOWANCE, cwd=ROOT):
        return None
    return json.loads(git("show", f"{sha}:{ALLOWANCE}", cwd=ROOT))


def extract(sha: str, dest: Path) -> Path:
    """Materialize only the application and kernel under a new directory.

    Args:
        sha: Full commit ID.
        dest: Fresh path in the temporary workspace.

    Returns:
        Root of the extracted sources.
    """
    dest.mkdir()
    archive = git_bytes(
        "archive", sha, "packages/exactdocs/src", "packages/exactdocs-kernel/src", cwd=ROOT
    )
    with tarfile.open(fileobj=BytesIO(archive)) as source:
        source.extractall(dest, filter="data")
    return dest


def snapshot(dest: Path, repo: Path) -> dict[str, Any]:
    """Run one isolated probe against the shared read-only fixture repository.

    Args:
        dest: Extracted revision root.
        repo: Shared fixture repository.

    Returns:
        The application snapshot or a named import failure.
    """
    roots = [
        dest / "packages/exactdocs/src",
        dest / "packages/exactdocs-kernel/src",
        FIXTURES,
        PACKAGE / "evals",
    ]
    output = dest / SNAPSHOT
    subprocess.run(  # ruff: ignore[subprocess-without-shell-equals-true]  # fixed Python command
        [sys.executable, "-s", "-P", "-m", "archcompare.capture", output, repo],
        env={
            "PATH": os.environ["PATH"],
            "HOME": str(dest),
            "EXACTDOCS_DATA_DIR": str(dest / "data"),
            "PYTHONPATH": os.pathsep.join(map(str, roots)),
        },
        cwd=dest,
        check=True,
    )
    return json.loads(output.read_text(encoding="utf-8"))


def pair(base: Path, head: Path, repo: Path) -> tuple[dict[str, Any], dict[str, Any]]:
    """Run independent interpreters concurrently, preserving base/head order.

    Args:
        base: Extracted base tree.
        head: Extracted candidate tree.
        repo: Shared fixture repository.

    Returns:
        Snapshots in revision order, regardless of completion order.
    """
    with ThreadPoolExecutor(max_workers=2) as pool:
        before = pool.submit(snapshot, base, repo)
        after = pool.submit(snapshot, head, repo)
        return before.result(), after.result()
