"""What a line does between blocks: close one, start a term, end a paragraph."""

import re

from exactdocs.ingestion.constants._asciidoc import (
    _BLOCK_ANCHOR,
    _BLOCK_ATTRIBUTES,
    _DELIMITER,
    _DESCRIPTION_ITEM,
    _MARK,
)


def closes(line: str, opening: str) -> bool:
    """Tell whether a line closes the delimited block an opening line started.

    Args:
        line: The line.
        opening: The opening delimiter.

    Returns:
        True when it closes it.
    """
    line = line.rstrip()
    if opening.startswith("```"):
        return line == "```"
    return line == opening


def is_term(line: str) -> bool:
    """Tell whether a line starts a description list item (and is not a macro or URL).

    Args:
        line: The line.

    Returns:
        True for ``term:: definition``.
    """
    found = _DESCRIPTION_ITEM.match(line)
    return bool(found) and not re.match(r"^\s*[\w-]+::\S", line) and "://" not in line


def interrupts(line: str) -> bool:
    """Tell whether a line ends the paragraph before it.

    Args:
        line: The line.

    Returns:
        True for a delimiter, block attributes or an anchor, or a marked line.
    """
    stripped = line.rstrip()
    return bool(
        stripped.startswith(_MARK)
        or (_DELIMITER.match(stripped) and stripped != "--")
        or _BLOCK_ANCHOR.match(stripped)
        or (_BLOCK_ATTRIBUTES.match(stripped) and not stripped.startswith("[["))
    )
