"""Cut the part of an included file that a directive's options name."""

import re
from collections.abc import Mapping

from exactdocs.ingestion.constants._restructuredtext import _LINES_SPEC


def clip(text: str, options: Mapping[str, str | None]) -> str:
    """Cut an included file as its line and marker options say.

    ``start-line``/``end-line`` first (0-based, as docutils), then ``start-after``/``start-at``
    and ``end-before``/``end-at`` (the marker's line excluded or kept).

    Args:
        text: The file's text.
        options: The directive's options.

    Returns:
        The part kept.
    """
    lines = text.splitlines()
    start, end = _number(options.get("start-line")), _number(options.get("end-line"))
    if start is not None or end is not None:
        lines = lines[start:end]
    for key, keep in (("start-after", False), ("start-at", True)):
        if marker := options.get(key):
            found = next((i for i, line in enumerate(lines) if marker in line), None)
            if found is not None:
                lines = lines[found if keep else found + 1 :]
    for key, keep in (("end-before", False), ("end-at", True)):
        if marker := options.get(key):
            found = next((i for i, line in enumerate(lines) if marker in line), None)
            if found is not None:
                lines = lines[: found + 1 if keep else found]
    return "\n".join(lines)


def _number(value: str | None) -> int | None:
    """Read a line-number option.

    Args:
        value: The option's text, if given.

    Returns:
        The number, or None when absent or not a number.
    """
    try:
        return int(value) if value is not None else None
    except ValueError:
        return None


def named_lines(text: str, spec: str) -> str:
    """Keep the lines ``:lines:`` names (``1,3,5-10,20-``, 1-based).

    Args:
        text: The file's text.
        spec: The option's value.

    Returns:
        The lines kept, in the order named.
    """
    lines = text.splitlines()
    kept: list[str] = []
    for item in spec.split(","):
        match = _LINES_SPEC.match(item)
        if match is None or not (match[1] or match[3]):
            continue
        first = int(match[1]) if match[1] else 1
        last = (int(match[3]) if match[3] else len(lines)) if match[2] else first
        kept.extend(lines[max(first - 1, 0) : last])
    return "\n".join(kept)


def dedent_by(text: str, amount: str) -> str:
    """Remove ``amount`` leading spaces from every line (not a number: the indent they share).

    Args:
        text: The code.
        amount: The option's value.

    Returns:
        The code, dedented.
    """
    lines = text.splitlines()
    try:
        width = int(amount)
    except ValueError:
        width = min((len(x) - len(x.lstrip(" ")) for x in lines if x.strip()), default=0)
    return "\n".join(x[min(width, len(x) - len(x.lstrip(" "))) :] for x in lines)


def python_object(text: str, name: str) -> str:
    """Keep the ``class`` or ``def`` named by ``:pyobject:`` (``Class.method`` inside a class).

    Args:
        text: A Python file's text.
        name: The object's dotted name.

    Returns:
        Its lines (decorators included), or the whole text when it is not found.
    """
    lines = text.splitlines()
    start, end, indent = 0, len(lines), -1
    for part in name.split("."):
        pattern = re.compile(rf"^(\s*)(?:async\s+)?(?:def|class)\s+{re.escape(part)}\b")
        found = next(
            (
                (i, len(m[1]))
                for i in range(start, end)
                if (m := pattern.match(lines[i])) and len(m[1]) > indent
            ),
            None,
        )
        if found is None:
            return text
        start, indent = found
        end = next(
            (
                j
                for j in range(start + 1, end)
                if lines[j].strip() and len(lines[j]) - len(lines[j].lstrip()) <= indent
            ),
            end,
        )
    while start > 0 and lines[start - 1].lstrip().startswith("@"):
        start -= 1
    while end > start and not lines[end - 1].strip():
        end -= 1
    return "\n".join(lines[start:end])
