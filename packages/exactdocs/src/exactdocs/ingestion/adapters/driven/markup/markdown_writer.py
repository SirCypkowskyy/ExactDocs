"""Markdown written by the markup converters (reStructuredText, AsciiDoc, DocBook).

Fences, code spans, escaped text, heading slugs, list and table pieces, as the chunker and the
reader read them back.
"""

import re
from collections.abc import Sequence
from typing import Literal

from exactdocs.ingestion.constants._markup import (
    _INLINE_SPECIAL,
    _SLUG_DROP,
    _UNDERSCORE_EDGE,
)
from exactdocs.ingestion.models import check_time, commonmark_parser, token_text

_markdown = commonmark_parser()


def longest_backticks(text: str) -> int:
    """Length of the longest run of backticks in ``text``.

    Args:
        text: Any text.

    Returns:
        The length (0 without backticks).
    """
    return max((len(run) for run in re.findall(r"`+", text)), default=0)


def fence(code: str, language: str) -> str:
    """Write a fenced code block that no backtick run in the code can close.

    Args:
        code: The code (a carriage return ends a line in Markdown, so it becomes a newline).
        language: Its language ('' for none).

    Returns:
        The fenced block.
    """
    tick = "`" * max(3, longest_backticks(code) + 1)
    code = re.sub(r"\r\n?", "\n", code).strip("\n")
    return f"{tick}{language}\n{code}\n{tick}" if code else f"{tick}{language}\n{tick}"


def code_span(text: str) -> str:
    """Write inline code that no backtick run in it can close.

    Args:
        text: The code (newlines become spaces).

    Returns:
        The code span ('' for no code).
    """
    text = text.replace("\n", " ")
    if not text:
        return ""
    tick = "`" * (longest_backticks(text) + 1)
    pad = " " if text.startswith("`") or text.endswith("`") or text.strip() != text else ""
    return f"{tick}{pad}{text}{pad}{tick}"


def escape(text: str) -> str:
    """Escape running text so Markdown reads it as text (line ends become spaces).

    Every converter writes its text through here, so this also looks at the file's time limit.

    Args:
        text: Plain text.

    Returns:
        The Markdown.
    """
    check_time()
    text = _INLINE_SPECIAL.sub(lambda m: "\\" + m[0], re.sub(r"\r\n?|\n", " ", text))
    return _UNDERSCORE_EDGE.sub(r"\\_", text)


def link_target(uri: str) -> str:
    """Write a link target Markdown reads whole.

    Args:
        uri: The target.

    Returns:
        It, in angle brackets when it has spaces, parentheses or angle brackets.
    """
    return f"<{uri}>" if re.search(r"[\s()<>]", uri) else uri


def shown_text(markdown: str) -> str:
    """The text a heading shows, read back with the chunker's parser (for its anchor).

    Args:
        markdown: The heading's Markdown.

    Returns:
        The text.
    """
    return "".join(token_text(inline) for inline in _markdown.parseInline(markdown))


def slug(text: str, used: dict[str, int]) -> str:
    """GitHub's heading slug, as the Markdown chunker and the reader compute it.

    Args:
        text: The heading's plain text.
        used: Slugs issued in this article; the new one is added.

    Returns:
        The slug, unique within the article.
    """
    base = _SLUG_DROP.sub("", text.lower()).replace(" ", "-")
    slug, n = base, used.get(base, 0)
    while slug in used:
        n += 1
        slug = f"{base}-{n}"
    used[base], used[slug] = n, 0
    return slug


def prefixed(text: str, first: str, rest: str) -> str:
    """Prefix the first line of a block with ``first`` and the others with ``rest``.

    Blank lines get ``rest`` without its trailing spaces.

    Args:
        text: The block.
        first: The first line's prefix.
        rest: The other lines' prefix.

    Returns:
        The block, prefixed.
    """
    lines = text.split("\n")
    out = [first + lines[0]]
    out.extend((rest + line) if line else rest.rstrip() for line in lines[1:])
    return "\n".join(out)


def inline_first(blocks: list[str], label: str) -> list[str]:
    """Put a label before the first block: on its line when that is a one-line paragraph.

    Args:
        blocks: The blocks.
        label: The label, as Markdown.

    Returns:
        The blocks, the label first.
    """
    if blocks and "\n" not in blocks[0] and not blocks[0].startswith(("```", ">", "- ", "|")):
        return [f"{label}: {blocks[0]}", *blocks[1:]]
    return [label, *blocks]


def wrapped(marker: Literal["*", "**"], text: str) -> str:
    """Wrap inline Markdown in emphasis markers (spaces at its ends stay outside).

    Args:
        marker: ``*`` or ``**``.
        text: The content.

    Returns:
        The emphasis, or the text when it is blank.
    """
    stripped = text.strip()
    if not stripped:
        return text
    lead = text[: len(text) - len(text.lstrip())]
    trail = text[len(text.rstrip()) :]
    return f"{lead}{marker}{stripped}{marker}{trail}"


def table_row(cells: Sequence[str]) -> str:
    """Write a pipe table row.

    Args:
        cells: The cells, as Markdown.

    Returns:
        The row.
    """
    return "| " + " | ".join(cells) + " |"


def dedented(lines: list[str]) -> list[str]:
    """Remove the indentation the lines share.

    Args:
        lines: The lines.

    Returns:
        The lines, dedented.
    """
    width = min((len(x) - len(x.lstrip()) for x in lines if x.strip()), default=0)
    return [x[width:] for x in lines]


def joined(items: Sequence[str]) -> str:
    """Join list items: tight when each is one line, else with blank lines between.

    Args:
        items: The items, as Markdown.

    Returns:
        The list.
    """
    return ("\n" if all("\n" not in item for item in items) else "\n\n").join(items)
