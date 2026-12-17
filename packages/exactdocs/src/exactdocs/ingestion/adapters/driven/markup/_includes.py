"""Resolve repository paths and reject invalid, recursive or overly deep includes."""

from collections.abc import Sequence

from exactdocs.ingestion.constants._restructuredtext import MAX_INCLUDE_DEPTH
from exactdocs.ingestion.models import IncludeRefused


def repository_path(target: str, *, folder: str, root: str = "") -> str | None:
    """Walk a path an article names from a folder of the repository.

    ``.`` and empty parts are skipped and ``..`` goes up a folder.

    Args:
        target: The path as written, with surrounding whitespace ignored.
        folder: The directory for relative paths.
        root: The base for a leading slash, defaulting to the repository root.

    Returns:
        The repository path, or None when it is empty, leaves the repository, enters ``.git``,
        or is not a plain path (a URL, a backslash, an unprintable character).
    """
    target = target.strip()
    base = root if target.startswith("/") else folder
    if not target or "\\" in target or not target.isprintable() or "://" in target:
        return None
    parts = [p for p in base.split("/") if p]
    for part in target.split("/"):
        if part == "..":
            if not parts:
                return None
            parts.pop()
        elif part not in {"", "."}:
            parts.append(part)
    if not parts or any(p.lower() == ".git" for p in parts):
        return None
    return "/".join(parts)


def include_path(path: str | None, chain: Sequence[str]) -> str | IncludeRefused:
    """Check a resolved include before reading its file.

    Args:
        path: The resolved repository path, if valid.
        chain: The current file and its enclosing includes.

    Returns:
        The path to read or a refusal explaining why it cannot be read.
    """
    if path is None:
        return IncludeRefused(reason="not a path inside the repository")
    if path in chain:
        return IncludeRefused(reason="it includes itself")
    if len(chain) > MAX_INCLUDE_DEPTH:
        return IncludeRefused(reason=f"more than {MAX_INCLUDE_DEPTH} levels deep")
    return path
