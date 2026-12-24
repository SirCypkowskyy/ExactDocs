"""What the preprocessor's directives ask for: an ``ifeval``'s truth, an include's lines."""

import re

from exactdocs.ingestion.constants._asciidoc import _COMPARISONS, _EVAL, _LINE_RANGE, _TAG_MARKER


def compare(expression: str) -> bool:
    """Evaluate an ``ifeval`` comparison: numbers as numbers, anything else as text.

    Args:
        expression: ``a == b`` (attributes already substituted).

    Returns:
        Its truth; False when it is not a comparison.
    """
    match = _EVAL.match(expression)
    if match is None:
        return False
    left, right = (match[side].strip().strip("\"'") for side in (1, 3))
    comparison = _COMPARISONS[match[2]]
    try:
        return comparison(float(left), float(right))
    except ValueError:
        return comparison(left, right)


def selected(lines: list[str], options: dict[str, str]) -> list[str]:
    """Keep the lines an include's ``lines`` or ``tag``/``tags`` option selects.

    Tag markers (``tag::name[]``, ``end::name[]``) are always left out.

    Args:
        lines: The included file's lines.
        options: The include's named options.

    Returns:
        The lines kept.
    """
    if spec := options.get("lines"):
        kept: list[str] = []
        for part in re.split(r"[;,]", spec):
            if (found := _LINE_RANGE.match(part)) is not None:
                first = int(found[1])
                last = first if found[2] is None else int(found[2] or -1)
                kept.extend(lines[max(first, 1) - 1 : len(lines) if last < 0 else last])
        return kept
    names = [n.strip() for n in re.split(r"[;,]", options.get("tags", options.get("tag", "")))]
    return _tagged(lines, [n for n in names if n])


def _tagged(lines: list[str], names: list[str]) -> list[str]:
    """Keep the lines of the tagged regions named (``x``, ``!x``, ``*``, ``**``).

    Args:
        lines: The included file's lines.
        names: The tags asked for (none: every line).

    Returns:
        The lines kept, without the tag markers.
    """
    positive = [n for n in names if not n.startswith("!")]
    wanted = {n for n in positive if n not in {"*", "**"}}
    unwanted = {n[1:] for n in names if n.startswith("!")}
    untagged = not positive or "**" in positive  # only exclusions: they start from ``**``
    tagged = "*" not in unwanted and (not positive or "*" in positive or "**" in positive)
    kept: list[str] = []
    open_tags: list[str] = []
    for line in lines:
        if marker := _TAG_MARKER.search(line):
            if marker[1] == "tag":
                open_tags.append(marker[2])
            elif marker[2] in open_tags:
                open_tags.remove(marker[2])
            continue
        decided = next(
            (tag not in unwanted for tag in reversed(open_tags) if tag in wanted | unwanted), None
        )
        if decided is None:
            decided = tagged if open_tags else untagged
        if decided:
            kept.append(line)
    return kept
