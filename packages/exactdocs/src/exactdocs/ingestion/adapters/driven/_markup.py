"""What the markup converters (reStructuredText, AsciiDoc) share beyond the Markdown they write.

Which repository path an article names, which includes are refused, and how what was not
converted is said in one problem.
"""

from collections.abc import Sequence

from exactdocs.ingestion.constants import MAX_INCLUDE_DEPTH, MAX_MARKUP_REASON


def repository_path(base: str, target: str) -> str | None:
    """Walk a path an article names from a folder of the repository.

    ``.`` and empty parts are skipped and ``..`` goes up a folder. A leading ``/`` adds nothing,
    so the caller picks ``base`` for it (the repository root, or Sphinx's source root).

    Args:
        base: The folder the path starts from ('' for the repository root).
        target: The path as written, trimmed.

    Returns:
        The repository path, or None when it is empty, leaves the repository, enters ``.git``,
        or is not a plain path (a URL, a backslash, an unprintable character).
    """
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


def include_refusal(path: str | None, chain: Sequence[str]) -> str | None:
    """Say why an include is refused before its file is read, if it is.

    Args:
        path: The repository path it names, or None when it names none.
        chain: The file the include is in, then the files that included it up to the article.

    Returns:
        The reason, in words for users, or None when the file may be read.
    """
    if path is None:
        return "not a path inside the repository"
    if path in chain:
        return "it includes itself"
    if len(chain) > MAX_INCLUDE_DEPTH:
        return f"more than {MAX_INCLUDE_DEPTH} levels deep"
    return None


def markup_problem(markup: str, said: Sequence[str]) -> tuple[str, ...]:
    """Say what of a file was not converted, in one line within ``MAX_MARKUP_REASON``.

    Args:
        markup: The markup's name, the line's prefix (``reStructuredText``, ``AsciiDoc``).
        said: What was not converted, in order, without repeats.

    Returns:
        One problem, or none when nothing was said.
    """
    if not said:
        return ()
    text = f"{markup}: " + "; ".join(said)
    if len(text) > MAX_MARKUP_REASON:
        text = text[: MAX_MARKUP_REASON - 1] + "…"
    return (text,)
