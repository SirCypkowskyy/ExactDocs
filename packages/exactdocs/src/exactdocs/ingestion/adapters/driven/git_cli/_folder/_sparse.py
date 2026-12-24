"""Sparse-checkout lines for a selection and for single files."""

import re

from exactdocs.ingestion.constants._git import (
    _HEAVY_PATTERNS,
    _MAX_BRACE_EXPANSIONS,
    _ROOT_CONTEXT7,
    _ROOT_README,
)
from exactdocs.ingestion.models import PathSelection


def sparse_patterns(selection: PathSelection) -> list[str]:
    """Non-cone sparse-checkout patterns that cover (at least) every file the selection picks.

    Includes come first, the root README next, then exclusions as ``!`` lines (the last matching
    line wins, as with ``PathSelection``), and the root ``context7.json`` at the very end.
    Over-fetching is harmless because the importer applies ``PathSelection.selects`` again; a
    folder pattern brings its non-article files too.

    Args:
        selection: The library's paths.

    Returns:
        The sparse-checkout lines, in order.
    """
    # ponytail: no include means "all articles", fetched as every file; narrow it if repos with
    # big non-doc trees show up.
    if selection.include:
        parts = [_anchored(i) for i in selection.include]
        # An overflowing include fetches everything; `{}` (no patterns) fetches only the README.
        includes = ["/*"] if None in parts else [p for part in parts if part for p in part]
    else:
        includes = ["/*"]
    # An overflowing exclusion is dropped: over-fetching is safe, `selects` runs again later.
    excludes = [f"!{p}" for e in selection.exclude if (part := _anchored(e)) for p in part]
    # Media and binaries are never articles: left out, they cannot trip the size bound. An image an
    # article names is fetched on its own, within its own bounds.
    heavy = [f"!{suffix_pattern}" for suffix_pattern in _HEAVY_PATTERNS]
    return [*includes, *_ROOT_README, *excludes, *heavy, _ROOT_CONTEXT7]


def literal(path: str) -> str | None:
    """Return a sparse-checkout line that matches exactly this repository path, or ``None``.

    Glob characters are escaped, so a hostile file name cannot widen the checkout; a path with
    a control character (a newline would start a new pattern) is refused.

    Args:
        path: A repository path.

    Returns:
        The line, or ``None`` for an empty path or one with a control character.
    """
    if not path or not path.isprintable():
        return None
    escaped = re.sub(r"([\\*?\[\]])", r"\\\1", path)
    return "/" + (escaped[:-1] + "\\ " if escaped.endswith(" ") else escaped)


def _anchored(pattern: str) -> list[str] | None:
    """Expand ``{a,b}`` choices, escape ``[`` and anchor at the repository root.

    Returns ``None`` when there are too many choices, ``[]`` for a pattern matching nothing.

    Args:
        pattern: A path pattern of the selection.

    Returns:
        The sparse-checkout lines, ``None`` or ``[]``.
    """
    match = re.search(r"\{([^{}]*)\}", pattern)
    if match is None:
        return ["/" + pattern.replace("[", "\\[")]
    if not match[1]:
        return []  # `{}` matches nothing
    expanded: list[str] = []
    for option in match[1].split(","):
        part = _anchored(pattern[: match.start()] + option + pattern[match.end() :])
        if part is None:
            return None
        expanded += part
    return expanded if len(expanded) <= _MAX_BRACE_EXPANSIONS else None
