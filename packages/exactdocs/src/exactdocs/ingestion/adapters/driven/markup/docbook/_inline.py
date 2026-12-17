"""DocBook running text written as inline Markdown: code, emphasis, links, footnotes, images."""

from collections.abc import Iterator
from xml.etree.ElementTree import Element  # ruff: ignore[suspicious-xml-etree-import] - a type

from exactdocs.ingestion.adapters.driven.markup.docbook._context import Context
from exactdocs.ingestion.adapters.driven.markup.markdown_writer import code_span, escape, wrapped
from exactdocs.ingestion.constants._markup import (
    _BLOCKS,
    _BOLD_ROLES,
    _CODE,
    _DROPPED,
    _IMAGES,
    _INLINE,
    _ITALIC,
    _NAMESPACE,
    _SECTIONS,
    _SPACE,
)


def is_block(element: Element) -> bool:
    """Tell whether an element is a block of its own rather than part of running text.

    An element DocBook does not name here is a block when it holds one.

    Args:
        element: The element.

    Returns:
        True for a block.
    """
    tag = element.tag
    if tag in _BLOCKS or tag in _SECTIONS:
        return True
    if tag in _INLINE or tag in _DROPPED:
        return False
    return any(is_block(child) for child in element)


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

    Args:
        element: The element.

    Yields:
        Each piece of text.
    """
    yield element.text or ""
    for child in element:
        if child.tag not in _DROPPED and child.tag != "footnote":
            yield from _texts(child)
        yield child.tail or ""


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
        written = f" {inline(child, context)} " if is_block(child) else piece(child, context)
        parts.extend((written, escape(child.tail or "")))
    return _SPACE.sub(" ", "".join(parts)).strip()


def piece(element: Element, context: Context) -> str:
    """Write one inline element as Markdown.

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
        text = plain(element)
        return code_span(text) if text else ""
    if tag == "emphasis" and element.get("role", "").lower() in _BOLD_ROLES:
        return wrapped("**", inline(element, context))
    if tag in _ITALIC:
        return wrapped("*", inline(element, context))
    if tag == "footnote":
        context.footnotes.append(inline(element, context))
        return f"[^{len(context.footnotes)}]"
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
        return image(element)
    if element.tag in {"xref", "link", "ulink", "email"}:
        return _link(element, context)
    if element.tag == "quote":
        return f"\u201c{inline(element, context)}\u201d"
    return inline(element, context)


def _link(element: Element, context: Context) -> str:
    """Write a cross reference or a link: to a section of this file, to a URL, or its words.

    A cross reference to another file shows its target's ``id`` (#753 leaves titles to a
    follow-up).

    Args:
        element: An ``xref``, ``link``, ``ulink`` or ``email``.
        context: The conversion's context.

    Returns:
        The Markdown.
    """
    attributes = {_NAMESPACE.sub("", k): v for k, v in element.attrib.items()}
    text = inline(element, context)
    target = attributes.get("linkend", "")
    if target:
        title, anchor = context.anchors.get(target, ("", ""))
        shown = text or escape(title or target)
        return f"[{shown}](#{anchor})" if anchor else shown
    url = attributes.get("url") or attributes.get("href") or ""
    if element.tag == "email":
        url = f"mailto:{plain(element)}"
    if not url or any(c in url for c in " <>()"):
        return text or escape(url)
    return f"[{text or escape(url)}]({url})"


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
    if any(c in target for c in " <>()"):
        return escape(words or target)
    return f"![{escape(words)}]({target})"
