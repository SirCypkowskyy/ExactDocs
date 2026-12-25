"""What a DocBook file's attributes hold: numbers, addresses, and the elements they refer to.

A file can write anything in them, so each is checked before anything is counted or written with
it.
"""

from xml.etree.ElementTree import Element  # ruff: ignore[suspicious-xml-etree-import] - a type

from exactdocs.ingestion.adapters.driven.markup.docbook._context import Context
from exactdocs.ingestion.adapters.driven.markup.markdown_writer import escape
from exactdocs.ingestion.constants._markup import _MAX_DIGITS, _MAX_EXPANDED, _NOT_IN_TARGET
from exactdocs.ingestion.constants._restructuredtext import _LANGUAGE_TOKEN


def number(text: str, default: int) -> int:
    """Read a whole number.

    Args:
        text: The attribute (empty for none).
        default: What anything but one to ``_MAX_DIGITS`` ASCII digits counts as.

    Returns:
        The number.
    """
    return int(text) if text.isascii() and text.isdigit() and len(text) <= _MAX_DIGITS else default


def fence_language(text: str) -> str:
    """Read a listing's language, left out unless it is one word a code fence's info string takes.

    Args:
        text: The ``language`` attribute.

    Returns:
        The language; empty for one with white space, a backtick or the like.
    """
    return text if _LANGUAGE_TOKEN.fullmatch(text) else ""


def is_target(text: str) -> bool:
    """Tell whether an address can stand in a Markdown link as it is.

    Args:
        text: A link's or an image's address.

    Returns:
        False for one with white space, parentheses or angle brackets.
    """
    return _NOT_IN_TARGET.search(text) is None


def footnote_mark(element: Element, context: Context) -> str:
    """Write the mark of a footnote, numbered when the text first refers to it.

    The footnotes' texts are written after the article's, so each is written once, and one that
    refers to itself or to a later one is no special case.

    Args:
        element: A ``footnote``, or a ``footnoteref`` to one.
        context: The conversion's context.

    Returns:
        The mark (``[^1]``); nothing for a reference to a footnote the file does not have, which
        the notes name.
    """
    name = element.get("linkend", "")
    note = element if element.tag == "footnote" else context.footnote_ids.get(name)
    if note is None:
        context.notes.append(f"footnote not found: {name}")
        return ""
    if note not in context.footnote_numbers:
        context.footnotes.append(note)
        context.footnote_numbers[note] = len(context.footnotes)
    return f"[^{context.footnote_numbers[note]}]"


def cross_reference(target: str, endterm: str, text: str, context: Context) -> str:
    """Write a cross reference: a link to its target's section, in this file or another one.

    It shows its own words, else the ``endterm`` element's, else its target's title. The titles
    and links cross references repeat are charged to the context's budget; past it a reference
    shows its own words, or its target's ``id``, without a link, as one to an unknown ``id`` does.

    Args:
        target: The target's ``id``.
        endterm: The ``id`` of the element whose words it shows, if any.
        text: The reference's own words, as Markdown.
        context: The conversion's context.

    Returns:
        The Markdown.
    """
    title, anchor = context.anchors.get(target, ("", ""))
    link = f"#{anchor}" if anchor else ""
    words = "" if text else context.lookup.words(endterm)
    taken = bool(words)
    if not link:
        title, link = context.lookup.reference(target)
        taken = taken or bool(title or link)
        if not taken and context.lookup.index.targets.full:
            context.notes.append("not every id of the version is indexed")
    title = words or title
    cost = len(link.removeprefix("#")) + (0 if text else len(title))
    if cost > context.budget:
        context.notes.append(f"cross references past {_MAX_EXPANDED} characters are not linked")
        return text or escape(target)
    context.budget -= cost
    shown = text or escape(title or target)
    written = f"[{shown}]({link})" if link else shown
    if taken:
        context.lookup.used.setdefault(f"reference {written}")
    return written
