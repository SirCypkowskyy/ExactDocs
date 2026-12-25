"""DocBook running text written as inline Markdown: code, emphasis, links, footnotes, images."""

from collections.abc import Iterator
from xml.etree.ElementTree import Element  # ruff: ignore[suspicious-xml-etree-import] - a type

from exactdocs.ingestion.adapters.driven.markup.docbook._attributes import (
    cross_reference,
    footnote_mark,
    is_target,
)
from exactdocs.ingestion.adapters.driven.markup.docbook._context import Context
from exactdocs.ingestion.adapters.driven.markup.markdown_writer import code_span, escape, wrapped
from exactdocs.ingestion.constants._markup import (
    _ALTERNATIVES,
    _BLOCKS,
    _BOLD_ROLES,
    _CODE,
    _DROPPED,
    _IMAGES,
    _INLINE,
    _ITALIC,
    _MIXED_ENTRIES,
    _NAMESPACE,
    _SECTIONS,
    _SEES,
    _SPACE,
)


def is_block(element: Element, context: Context) -> bool:
    """Tell whether an element is a block of its own rather than part of running text.

    An element DocBook does not name here is a block when it holds one; the answer is kept in
    the context, so each element is looked at once however deeply such elements nest.

    Args:
        element: The element.
        context: The conversion's context.

    Returns:
        True for a block.
    """
    known = context.blocks.get(element)
    if known is None:
        tag = element.tag
        if tag in _BLOCKS or tag in _SECTIONS:
            known = True
        elif tag in _INLINE or tag in _DROPPED:
            known = False
        else:
            known = any(is_block(child, context) for child in element)
        context.blocks[element] = known
    return known


def plain(element: Element) -> str:
    """The element's text as one line, index terms and comments for authors left out.

    Args:
        element: The element.

    Returns:
        Its words, white space runs as one space.
    """
    return _SPACE.sub(" ", "".join(_texts(element))).strip()


def _texts(element: Element) -> Iterator[str]:
    """Yield the element's text pieces in order, without dropped elements (their tails kept).

    An ``optional`` part is put in ``[ ]``, a superscript after a caret and a key combination's
    keys are joined, as DocBook shows them.

    Args:
        element: The element.

    Yields:
        Each piece of text.
    """
    yield element.text or ""
    for child in element:
        if child.tag == "optional":
            yield from ("[", *_texts(child), "]")
        elif child.tag == "superscript":
            yield raised("".join(_texts(child)).strip())
        elif child.tag == "keycombo":
            yield _keys(child)
        elif child.tag not in _DROPPED and child.tag != "footnote":
            yield from _texts(child)
        yield child.tail or ""


def raised(text: str) -> str:
    """Write a superscript as the reStructuredText converter does: ``^32``, ``^(n+1)``.

    Args:
        text: The superscript.

    Returns:
        It, after a caret (nothing for a blank one).
    """
    return f"^{text}" if text.isalnum() else f"^({text})" if text else ""


def _keys(element: Element) -> str:
    """Write a key combination as its keys joined: ``Control+C``, or ``Esc x`` for a sequence.

    Args:
        element: A ``keycombo``.

    Returns:
        The keys.
    """
    joiner = " " if element.get("action") == "seq" else "+"
    return joiner.join(plain(key) for key in element if key.tag not in _DROPPED)


def inline(element: Element, context: Context) -> str:
    """Write an element's content as inline Markdown, blocks inside it flattened to text.

    Args:
        element: The element.
        context: The conversion's context.

    Returns:
        One line of Markdown.
    """
    parts = [escape(element.text or "")]
    for child in element:
        written = (
            f" {inline(child, context)} "
            if is_block(child, context)
            else piece(child, context, element.tag)
        )
        parts.extend((written, escape(child.tail or "")))
    return _SPACE.sub(" ", "".join(parts)).strip()


def piece(element: Element, context: Context, parent: str = "") -> str:
    """Write one inline element as Markdown, the spaces its words start and end with outside it.

    White space next to a child element only lays the source out and is left to the text around.
    A title is written by what it names, but one in a mixed bibliography entry is part of its text.

    Args:
        element: The element.
        context: The conversion's context.
        parent: The name of the element it is in, where that can matter.

    Returns:
        Its Markdown (empty for what is written as nothing).
    """
    if element.tag == "title" and parent in _MIXED_ENTRIES:
        written = wrapped("*", inline(element, context))
    else:
        written = _written(element, context)
    first = element.text or ""
    last = (element[-1].tail or "") if len(element) else first
    if not written:
        return ""
    before = " " if first.strip() and first[:1].isspace() else ""
    after = " " if last.strip() and last[-1:].isspace() else ""
    return f"{before}{written}{after}"


def _written(element: Element, context: Context) -> str:
    """Write one inline element as Markdown, without the spaces at its ends.

    Args:
        element: The element.
        context: The conversion's context.

    Returns:
        Its Markdown (empty for what is written as nothing).
    """
    tag = element.tag
    if tag in _DROPPED:
        return ""
    if tag in _CODE:
        text = _keys(element) if tag == "keycombo" else plain(element)
        return code_span(text) if text else ""
    if tag == "emphasis" and element.get("role", "").lower() in _BOLD_ROLES:
        return wrapped("**", inline(element, context))
    if tag in _ITALIC:
        return wrapped("*", inline(element, context))
    if tag in {"footnote", "footnoteref"}:
        return footnote_mark(element, context)
    return _other(element, context)


def _other(element: Element, context: Context) -> str:
    """Write an inline image, link or quote, or any other inline element's content.

    Args:
        element: The element.
        context: The conversion's context.

    Returns:
        Its Markdown.
    """
    if element.tag in _IMAGES:
        words = (inline(c, context) for c in element if c.tag in _ALTERNATIVES)
        return image(element) or " ".join(w for w in words if w)
    if element.tag in {"xref", "link", "ulink", "email"}:
        return _link(element, context)
    if element.tag == "quote":
        return f"\u201c{inline(element, context)}\u201d"
    return _marked(element, context)


def _marked(element: Element, context: Context) -> str:
    """Write an optional part, a superscript or a menu choice, or any other element's content.

    An ``optional`` part is put in ``[ ]``, a superscript after a caret as the reStructuredText
    converter writes it (``2^32``, not ``232``; ``x^(n+1)``) and a menu choice's steps are joined
    by ``>``.

    Args:
        element: The element.
        context: The conversion's context.

    Returns:
        Its Markdown.
    """
    if element.tag == "optional":
        return f"\\[{inline(element, context)}\\]"
    if element.tag == "superscript":
        return raised(inline(element, context))
    if element.tag == "menuchoice":
        return " > ".join(piece(c, context) for c in element if c.tag != "shortcut")
    return inline(element, context)


def _link(element: Element, context: Context) -> str:
    """Write a cross reference or a link: to an element with an ``id``, to a URL, or its words.

    Args:
        element: An ``xref``, ``link``, ``ulink`` or ``email``.
        context: The conversion's context.

    Returns:
        The Markdown.
    """
    attributes = {_NAMESPACE.sub("", k): v for k, v in element.attrib.items()}
    text = inline(element, context)
    if attributes.get("linkend"):
        return cross_reference(attributes["linkend"], attributes.get("endterm", ""), text, context)
    url = attributes.get("url") or attributes.get("href") or ""
    if element.tag == "email":
        url = f"mailto:{plain(element)}"
    if not url or not is_target(url):
        return text or escape(url)
    return f"[{text or escape(url)}]({url})"


def see(element: Element, context: Context) -> str:
    """Write a glossary's reference to another term: ``See``, or ``See also``, and the term.

    Args:
        element: A ``glosssee`` or ``glossseealso``.
        context: The conversion's context.

    Returns:
        The sentence, linked when ``otherterm`` names a known entry; empty without a term.
    """
    term, target = inline(element, context), element.get("otherterm", "")
    term = cross_reference(target, "", term, context) if target else term
    return f"{_SEES[element.tag]} {term}." if term else ""


def image(element: Element) -> str:
    """Write the first image an element holds, its text alternative as the description.

    Args:
        element: A ``mediaobject``, ``figure``, ``graphic`` or the like.

    Returns:
        The image, or nothing when it names no file.
    """
    found = next((e for e in element.iter() if e.get("fileref")), None)
    if found is None:
        return ""
    words = next((plain(e) for e in element.iter() if e.tag in {"phrase", "alt"}), "")
    target = found.get("fileref", "")
    if not is_target(target):
        return escape(words or target)
    return f"![{escape(words)}]({target})"
