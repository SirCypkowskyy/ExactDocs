"""DocBook lists written as Markdown lists: bulleted, numbered, and lists of terms."""

from collections.abc import Callable
from xml.etree.ElementTree import Element  # ruff: ignore[suspicious-xml-etree-import] - a type

from exactdocs.ingestion.adapters.driven.markup.docbook._attributes import number
from exactdocs.ingestion.adapters.driven.markup.docbook._context import Context
from exactdocs.ingestion.adapters.driven.markup.docbook._inline import inline, see
from exactdocs.ingestion.adapters.driven.markup.markdown_writer import (
    inline_first,
    joined,
    prefixed,
)
from exactdocs.ingestion.constants._markup import _LISTS, _ORDERED, _TERM_LISTS

type Render = Callable[[Element, Context], list[str]]
"""Writes an element's content as Markdown blocks."""


def items(element: Element, context: Context, render: Render) -> list[str]:
    """Write a bulleted or numbered list (``itemizedlist``, ``orderedlist``, ``procedure``...).

    An item's own title (a ``step``'s) is written in bold before its content.

    Args:
        element: The list.
        context: The conversion's context.
        render: Writes an item's content as blocks.

    Returns:
        The list as one block, or none for a list without items.
    """
    ordered = element.tag in _ORDERED
    position = number(element.get("startingnumber", ""), 1)
    written: list[str] = []
    for item in (c for c in element if c.tag == _LISTS[element.tag]):
        marker = f"{position}. " if ordered else "- "
        position += 1
        rendered = render(item, context)
        title = item.find("title")
        if title is not None and (text := inline(title, context)):
            rendered = inline_first(rendered, f"**{text}**")
        content = "\n\n".join(rendered)
        written.append(prefixed(content, marker, " " * len(marker)) if content else marker.strip())
    return [joined(written)] if written else []


def terms(element: Element, context: Context, render: Render) -> list[str]:
    """Write a list of terms (``variablelist``, glossary, Q and A): each entry an item, terms bold.

    Args:
        element: The list.
        context: The conversion's context.
        render: Writes a definition's content as blocks.

    Returns:
        The list as one block, or none for a list without entries.
    """
    entry_tag, term_tag, definition_tag = _TERM_LISTS[element.tag]
    written: list[str] = []
    for entry in (c for c in element if c.tag == entry_tag):
        words = [inline(t, context) for t in entry if t.tag == term_tag]
        term = (", " if definition_tag else "; ").join(f"**{w}**" for w in words if w)
        body = [block for d in entry if d.tag == definition_tag for block in render(d, context)]
        body.extend(see(d, context) for d in entry if d.tag == "glosssee")
        content = "\n\n".join(inline_first(body, term) if term else body)
        if content:
            written.append(prefixed(content, "- ", "  "))
    return [joined(written)] if written else []
