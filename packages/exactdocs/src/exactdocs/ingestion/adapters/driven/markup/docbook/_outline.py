"""A DocBook file's outline: each titled section's heading, and the anchors cross references use.

Headings are numbered before anything is written, so a cross reference to a section later in the
file finds its anchor. The anchor is the slug the Markdown chunker and the reader compute.
"""

from xml.etree.ElementTree import Element  # ruff: ignore[suspicious-xml-etree-import] - a type

from exactdocs.ingestion.adapters.driven.markup.docbook._context import Context
from exactdocs.ingestion.adapters.driven.markup.docbook._inline import inline
from exactdocs.ingestion.adapters.driven.markup.markdown_writer import shown_text, slug
from exactdocs.ingestion.constants._markup import _MAX_HEADING_LEVEL, _SECTIONS


def outline(root: Element, context: Context) -> None:
    """Give each titled section its heading level and text, and each such ``id`` its anchor.

    Footnotes are found here too, so a heading or a paragraph can refer to a later one.

    The root is level 1; a section is one level deeper than the titled section around it.

    Args:
        root: The file's root element.
        context: The conversion's context; its headings, anchors and footnote ids are filled in.
    """
    for note in root.iter("footnote"):
        if note.get("id"):
            context.footnote_ids.setdefault(note.get("id", ""), note)
    used: dict[str, int] = {}
    _visit(root, 1, context, used)


def _visit(element: Element, level: int, context: Context, used: dict[str, int]) -> None:
    """Number one element's sections, then those below them, in document order.

    Args:
        element: The element.
        level: The level a section here gets.
        context: The conversion's context.
        used: Anchors issued so far; added to.
    """
    deeper = level
    if element.tag in _SECTIONS and (title := section_title(element)) is not None:
        text = inline(title, context)
        if text:
            shown = shown_text(text)
            anchor = slug(shown, used)
            context.headings[element] = (min(level, _MAX_HEADING_LEVEL), text)
            if element.get("id"):
                context.anchors.setdefault(element.get("id", ""), (shown, anchor))
            deeper = level + 1
    for child in element:
        _visit(child, deeper, context, used)


def section_title(element: Element) -> Element | None:
    """Find a section's title: its own, the one in its info element, or a reference page's name.

    Args:
        element: A section.

    Returns:
        The title element, or None for a section without one.
    """
    for child in element:
        if child.tag == "title":
            return child
    for child in element:
        if child.tag == "info" or child.tag.endswith("info"):
            found = child.find("title")
            if found is not None:
                return found
    if element.tag != "refentry":
        return None
    found = element.find("refmeta/refentrytitle")
    return found if found is not None else element.find("refnamediv/refname")
