"""Fetch folders on disk: made, measured, cleaned of case twins and swept after a crash."""

import os
import shutil
import tempfile
import time
from collections.abc import Sequence
from contextlib import suppress
from pathlib import Path

from exactdocs.ingestion.constants._git import (
    _PREFIX,
    _RUN_PREFIX,
    FETCH_TIMEOUT_SECONDS,
    STALE_MARGIN_SECONDS,
)


def remove_twins(folder: Path, paths: Sequence[str]) -> tuple[str, ...]:
    """Remove each path not on disk under its own name, or on disk as one file with another.

    Args:
        folder: The checked-out folder, on a case-insensitive disk.
        paths: The paths git checked out.

    Returns:
        The paths removed, sorted.
    """
    named = set()
    for root, dirs, names in os.walk(folder):
        dirs[:] = [d for d in dirs if d != ".git"] if root == str(folder) else dirs
        named.update((Path(root) / name).relative_to(folder).as_posix() for name in names)
    files: dict[tuple[int, int], list[str]] = {}
    for path in paths:
        with suppress(OSError):  # not written: a name the disk refuses
            found = (folder / path).lstat()
            files.setdefault((found.st_dev, found.st_ino), []).append(path)
    left = {path for path in paths if path not in named}
    left.update(path for same in files.values() if len(same) > 1 for path in same)
    for path in left:
        if (folder / path).is_file():  # not a folder another path names under another case
            (folder / path).unlink()
    return tuple(sorted(left))


def make_folder(work_root: Path | None) -> str:
    """Create a fetch folder.

    Args:
        work_root: Where to create it; the temp dir when None.

    Returns:
        The new folder's path.
    """
    return tempfile.mkdtemp(prefix=_PREFIX, dir=work_root)


def sweep_stale_fetches(
    work_root: Path, older_than: float = FETCH_TIMEOUT_SECONDS + STALE_MARGIN_SECONDS
) -> None:
    """Delete fetch folders a crash left in ``work_root`` (blocking; call it in a thread).

    Only ``fetch-*`` children not touched for ``older_than`` seconds go, never ``work_root``
    itself, a symlinked ``work_root`` or a symlink inside it. The data directory must have
    exactly one job runner: a second one could not tell another runner's live folder from a
    stale one beyond its age.

    Args:
        work_root: The folder fetches are made in.
        older_than: Seconds since a folder was last touched before it counts as stale.
    """
    if work_root.is_symlink() or not work_root.is_dir():
        return
    limit = time.time() - older_than
    for prefix in (_PREFIX, _RUN_PREFIX):  # a crash can leave a call's credential files too
        for child in work_root.glob(prefix + "*"):
            if not child.is_symlink() and child.is_dir() and child.stat().st_mtime < limit:
                shutil.rmtree(child, ignore_errors=True)


def file_size(path: Path) -> int:
    """The size of ``path`` in bytes; 0 when there is no such file.

    Args:
        path: The file.

    Returns:
        Its size.
    """
    try:
        return path.lstat().st_size
    except FileNotFoundError:
        return 0


def measure(folder: Path) -> tuple[int, int]:
    """Total bytes and number of files below ``folder`` (links are not followed).

    Args:
        folder: The folder to measure.

    Returns:
        The bytes and the count of files.
    """
    size = count = 0
    for root, _, names in os.walk(folder):
        for name in names:
            with suppress(OSError):  # git may remove a file while we count
                size += (Path(root) / name).lstat().st_size
                count += 1
    return size, count
