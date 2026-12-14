"""Read objects of the local Git repository for the architecture checks."""

import shutil
import subprocess  # ruff: ignore[suspicious-subprocess-import]  # read local Git objects
from pathlib import Path


def git(root: Path, *args: str, stdin: bytes | None = None) -> bytes:
    """Run Git and return its output as it is, final newline included.

    Args:
        root: The repository.
        *args: The Git command.
        stdin: Bytes for the command to read.

    Returns:
        Its standard output.

    Raises:
        RuntimeError: Git is missing or the command failed.
    """
    binary = shutil.which("git")
    if not binary:
        message = "git is required to read the repository"
        raise RuntimeError(message)
    result = subprocess.run(  # ruff: ignore[subprocess-without-shell-equals-true]  # no shell
        [binary, *args], cwd=root, input=stdin, capture_output=True, check=False
    )
    if result.returncode:
        message = f"git {' '.join(args)}: {result.stderr.decode()}"
        raise RuntimeError(message)
    return result.stdout
