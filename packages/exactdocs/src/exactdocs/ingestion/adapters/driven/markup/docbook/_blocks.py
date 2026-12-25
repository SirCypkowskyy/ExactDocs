"""DocBook blocks written as Markdown: sections, paragraphs, code, admonitions, quotes, images.

An element's running text becomes paragraphs, cut around the blocks inside it (DocBook lets a
``para`` hold a list or a program listing). An element not named here is written as its
content, so its text is never lost.
"""

from collections.abc import Iterator
from xml.etree.ElementTree import Element  # ruff: ignore[suspicious-xml-etree-import] - a type

from exactdocs.ingestion.adapters.driven.markup.docbook._attributes import fence_language
from exactdocs.ingestion.adapters.driven.markup.docbook._context import Context
from exactdocs.ingestion.adapters.driven.markup.docbook._inline import (
    image,
    inline,
    is_block,
    piece,
    plain,
    raised,
    see,
)
from exactdocs.ingestion.adapters.driven.markup.docbook._lists import items, terms
from exactdocs.ingestion.adapters.driven.markup.docbook._tables import table
from exactdocs.ingestion.adapters.driven.markup.markdown_writer import (
    escape,
    fence,
    inline_first,
    prefixed,
)
from exactdocs.ingestion.constants._markup import (
    _ADMONITIONS,
    _ALTERNATIVES,
    _DROPPED,
    _IMAGES,
    _LISTS,
    _PARAGRAPH_START,
    _QUOTES,
    _SEES,
    _SPACE,
    _SYNOPSES,
    _SYNTAX_MARKS,
    _TABLES,
    _TERM_LISTS,
    _TITLED,
    _VERBATIM,
)


def blocks(element: Element, context: Context, skip: str = "") -> list[str]:
    """Write an element's content as blocks: its running text as paragraphs, its blocks.

    Args:
        element: The element.
        context: The conversion's context.
        skip: Child elements of this name are written by the caller, not here.

    Returns:
        The blocks, as Markdown.
    """
    written: list[str] = []
    run = [escape(element.text or "")]
    for child in element:
        if child.tag == skip:
            pass
        elif is_block(child, context):
            written.extend(_paragraph(run))
            written.extend(block(child, context))
            run = []
        else:
            run.append(piece(child, context, element.tag))
        run.append(escape(child.tail or ""))
    written.extend(_paragraph(run))
    return written


def block(element: Element, context: Context) -> list[str]:
    """Write one block element.

    Args:
        element: The element.
        context: The conversion's context.

    Returns:
        Its blocks (none for what is written as nothing).
    """
    tag = element.tag
    if tag in _DROPPED:
        return []
    if tag in _VERBATIM:
        code = "".join(_verbatim(element)).strip("\n")
        return [fence(code, fence_language(element.get("language", "")))]
    if tag in _SYNOPSES:
        return [fence(command_line(element) if tag == "cmdsynopsis" else plain(element), "")]
    if tag in _ADMONITIONS:
        return _alert(element, context)
    if tag in _LISTS:
        before = blocks(element, context, skip=_LISTS[tag])  # an introduction, as in a procedure
        return _titled(element, context, [*before, *items(element, context, blocks)])
    return _container(element, context)


def _container(element: Element, context: Context) -> list[str]:
    """Write a table, quote, image, one-line paragraph, reference name or section-like element.

    Args:
        element: The element.
        context: The conversion's context.

    Returns:
        Its blocks.
    """
    tag = element.tag
    if tag in _TABLES:
        return table(element, context)
    if tag in _QUOTES:
        inner = "\n\n".join(blocks(element, context))
        return [prefixed(inner, "> ", "> ")] if inner else []
    if tag in _IMAGES:
        words = (b for c in element if c.tag in _ALTERNATIVES for b in blocks(c, context))
        return [written] if (written := image(element)) else list(words)
    if tag in _SEES or tag == "bridgehead":
        written = see(element, context) if tag in _SEES else f"**{inline(element, context)}**"
        return [written] if written else []
    if tag == "refnamediv":
        return _names(element, context)
    return _section(element, context)


def _section(element: Element, context: Context) -> list[str]:
    """Write a section (its heading first), a titled block or any other element's content.

    Args:
        element: The element.
        context: The conversion's context.

    Returns:
        The blocks.
    """
    entry = _TERM_LISTS[element.tag][0] if element.tag in _TERM_LISTS else ""
    written = blocks(element, context, skip=entry)
    if entry:
        written.extend(terms(element, context, blocks))
    heading = context.headings.get(element)
    if heading is not None:
        return [f"{'#' * heading[0]} {heading[1]}", *written]
    if element.tag in _TITLED or entry:
        return _titled(element, context, written)
    return written


def _titled(element: Element, context: Context, written: list[str]) -> list[str]:
    """Put a block's own title (and subtitle), in bold, before its blocks.

    Args:
        element: The block.
        context: The conversion's context.
        written: Its blocks.

    Returns:
        The blocks, the title first when it has one.
    """
    titles = (inline(c, context) for c in element if c.tag in {"title", "subtitle"})
    text = ". ".join(t for t in titles if t)
    return inline_first(written, f"**{text}**") if text else written


def _alert(element: Element, context: Context) -> list[str]:
    """Write an admonition as a GitHub alert, its title (if any) in bold first.

    Args:
        element: A ``note``, ``tip``, ``important``, ``warning`` or ``caution``.
        context: The conversion's context.

    Returns:
        The block.
    """
    body = blocks(element, context)
    title = element.find("title")
    if title is not None and (text := inline(title, context)):
        body = inline_first(body, f"**{text}**")
    alert = "\n".join([f"[!{_ADMONITIONS[element.tag]}]", "\n\n".join(body)]).rstrip()
    return [prefixed(alert, "> ", "> ")]


def _names(element: Element, context: Context) -> list[str]:
    """Write a reference page's names and purpose: ``name, other — what it does``.

    Args:
        element: A ``refnamediv``.
        context: The conversion's context.

    Returns:
        The paragraph.
    """
    names = ", ".join(inline(n, context) for n in element if n.tag in {"refname", "refdescriptor"})
    purpose = " ".join(inline(p, context) for p in element if p.tag == "refpurpose")
    return _paragraph([" — ".join(x for x in (names, purpose) if x)])


def _verbatim(element: Element) -> Iterator[str]:
    """Yield a verbatim element's text exactly, index terms left out (their tails kept).

    An ``optional`` part is put in ``[ ]`` and a superscript after a caret, as in running text.

    Args:
        element: The element.

    Yields:
        Each piece of text.
    """
    yield element.text or ""
    for child in element:
        if child.tag == "optional":
            yield from ("[", *_verbatim(child), "]")
        elif child.tag == "superscript":
            yield raised("".join(_verbatim(child)))
        elif child.tag not in _DROPPED:
            yield from _verbatim(child)
        yield child.tail or ""


def command_line(element: Element) -> str:
    """Write a ``cmdsynopsis`` as the command line it describes, one line per ``sbr``.

    An ``arg`` or ``group`` is marked as DocBook shows it: ``[ ]`` optional (an ``arg``'s
    default), ``{ }`` required, ``|`` between a group's choices and ``...`` when repeated.

    Args:
        element: The ``cmdsynopsis``.

    Returns:
        Its lines.
    """
    return "\n".join(" ".join(line.split()) for line in _syntax(element).split("\n")).strip()


def _syntax(element: Element) -> str:
    """Write a synopsis element's content: its words, its arguments and groups marked.

    Args:
        element: The element.

    Returns:
        Its text, a line break where an ``sbr`` is.
    """
    parts = [element.text or ""]
    for child in element:
        if child.tag == "sbr":
            parts.append("\n")
        elif child.tag in {"arg", "group"}:
            parts.append(f" {_choice(child, in_group=element.tag == 'group')} ")
        elif child.tag not in _DROPPED:
            words = _syntax(child)
            parts.append(f" {words} " if element.tag == "cmdsynopsis" else words)
        parts.append(child.tail or "")
    return "".join(parts)


def _choice(element: Element, *, in_group: bool) -> str:
    """Write an ``arg`` or ``group``, marked by its ``choice`` and ``rep``.

    Args:
        element: The ``arg`` or ``group``.
        in_group: Whether it is one of a group's choices (unmarked unless it says otherwise).

    Returns:
        Its text.
    """
    if element.tag == "group":
        members = [c for c in element if c.tag not in _DROPPED and c.tag != "sbr"]
        written = (
            _choice(c, in_group=True) if c.tag in {"arg", "group"} else _syntax(c) for c in members
        )
        inner = " | ".join(" ".join(w.split()) for w in written)
    else:
        inner = " ".join(_syntax(element).split())
    default = "plain" if in_group else "opt"
    opening, closing = _SYNTAX_MARKS.get(element.get("choice", default), ("", ""))
    repeated = "..." if element.get("rep") == "repeat" else ""
    return f"{opening}{inner}{repeated}{closing}"


def _paragraph(run: list[str]) -> list[str]:
    """Write running text as a paragraph, escaped where Markdown would read a block start.

    Args:
        run: Inline Markdown pieces.

    Returns:
        The paragraph, or none when the text is only white space.
    """
    text = _SPACE.sub(" ", "".join(run)).strip()
    if not text:
        return []
    return [f"\\{text}" if _PARAGRAPH_START.match(text) else text]
