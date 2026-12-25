"""A code block's language and nodes."""

from docutils import nodes

from exactdocs.ingestion.constants._restructuredtext import (
    _LANGUAGE_TOKEN,
    _NO_LANGUAGE,
)


def code_language(value: str | None) -> str:
    """Keep what a Markdown fence's info string can carry of a language name.

    Args:
        value: A language as written (``python``, ``python+sql``, ``none``).

    Returns:
        The language, or '' for none.
    """
    match = _LANGUAGE_TOKEN.search(value or "")
    if match is None or match[0].lower() in _NO_LANGUAGE:
        return ""
    return match[0]


def code_node(text: str, language: str, caption: str | None = None) -> list[nodes.Node]:
    """Make the nodes of a code block: an optional caption, then the code.

    Args:
        text: The code.
        language: Its language ('' for none).
        caption: The block's caption, if any.

    Returns:
        The nodes.
    """
    block = nodes.literal_block(text, text)
    block["language"] = language
    if caption:
        return [nodes.paragraph("", "", nodes.emphasis(caption, caption)), block]
    return [block]
