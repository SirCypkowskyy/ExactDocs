"""A DocBook file's text made safe to parse: its DOCTYPE stripped, its entities expanded here.

The XML parser never sees a document type declaration, so it can neither fetch an external
entity nor expand one: every ``&name;`` is replaced before parsing (and XML outside a DOCTYPE
cannot declare an entity). An internal entity the file's own DOCTYPE declares
(``<!ENTITY name "text">``) becomes its text, an HTML character entity (``&mdash;``) its
character, and any other (``SYSTEM`` entities, entities declared in another file) stays as
written. Expansion stops at ``_MAX_EXPANDED`` characters and ``_MAX_ENTITY_DEPTH`` levels.
"""

import html.entities
import re
from xml.etree import ElementTree as ET  # ruff: ignore[suspicious-xml-etree-import] - see parsed
from xml.sax.saxutils import escape as xml_escape

from exactdocs.ingestion.adapters.driven.markup.docbook._context import Context
from exactdocs.ingestion.adapters.driven.markup.docbook._expansion import Expansion
from exactdocs.ingestion.constants._markup import (
    _COMMENT,
    _DECLARATION_OPENING,
    _DECLARATION_STOP,
    _DOCTYPE_START,
    _ENTITY_DECLARATION,
    _FRAGMENT,
    _MAX_ELEMENT_DEPTH,
    _MAX_ENTITY_DEPTH,
    _MAX_EXPANDED,
    _NAMESPACE,
    _PARAMETER_REFERENCE,
    _PROTECTED,
    _REFERENCE,
    _ROOTS,
    _XML_DECLARATION,
    _XML_PREDEFINED,
)
from exactdocs.ingestion.models import NotThisMarkup


def parsed(source: str, context: Context) -> ET.Element | NotThisMarkup:
    """Parse a DocBook file, its entities expanded and its element names without a namespace.

    Args:
        source: The file's text.
        context: The conversion's context: its notes get what was not converted, its budget
            what expansion left.

    Returns:
        The root element (for a file of several, an element holding them), or why the file is
        no DocBook (no root element, a root DocBook does not have).

    Raises:
        ParseError: The text is not well-formed XML (real SGML, a broken file), or
            its DOCTYPE never closes, or it declares a second one.
    """
    text, expansion = _without_doctype(source)
    unprotected = _unprotected(text, "")
    if _only_declarations(unprotected):
        return NotThisMarkup(reason="not DocBook: no root element")
    if _DOCTYPE_START.search(unprotected):
        message = "a second document type declaration"
        raise ET.ParseError(message)
    text = f"<{_FRAGMENT}>{_expanded(_XML_DECLARATION.sub('', text), expansion, 0)}</{_FRAGMENT}>"
    root = ET.fromstring(text)  # ruff: ignore[suspicious-xml-element-tree-usage] - no DOCTYPE
    for element in root.iter():
        element.tag = _NAMESPACE.sub("", element.tag) if isinstance(element.tag, str) else ""
    tops = list(root)
    if not tops:
        return NotThisMarkup(reason="not DocBook: no root element")
    if tops[0].tag not in _ROOTS:
        return NotThisMarkup(reason=f"not DocBook: root element <{tops[0].tag}>")
    loose = (root.text or "").strip() or any((e.tail or "").strip() for e in tops)
    if len(tops) == 1 and not loose:
        root = tops[0]
    if expansion.undefined:
        undefined = ", ".join(expansion.undefined)
        context.notes.append(f"undefined entities left as written: {undefined}")
    context.notes.extend(expansion.limits)
    context.budget = expansion.budget
    return root


def too_deep(root: ET.Element) -> bool:
    """Tell whether elements nest more than ``_MAX_ELEMENT_DEPTH`` deep, without recursing.

    Args:
        root: The parsed file.

    Returns:
        True when some element is deeper.
    """
    level = [root]
    for _ in range(_MAX_ELEMENT_DEPTH):
        level = [child for element in level for child in element]
        if not level:
            return False
    return True


def _without_doctype(source: str) -> tuple[str, Expansion]:
    """Cut the document type declaration out, keeping the internal entities it declares.

    Args:
        source: The file's text.

    Returns:
        The text without its DOCTYPE, and the expansion of its internal entities (first wins).
    """
    found = _DOCTYPE_START.search(_unprotected(source, " "))
    if found is None:
        return source, Expansion(entities={})
    end = _declaration_end(source, found.end())
    entities: dict[str, str] = {}
    declared = _unprotected(source[found.end() : end], "", (_COMMENT,))  # a value may hold CDATA
    for match in _ENTITY_DECLARATION.finditer(declared):
        entities.setdefault(match[1], match[2] if match[2] is not None else match[3])
    return source[: found.start()] + source[end:], Expansion(entities=entities)


def _declaration_end(source: str, start: int) -> int:
    """Find where a DOCTYPE ends: its ``>`` outside quotes, comments and the internal subset.

    Args:
        source: The file's text.
        start: Just after ``<!DOCTYPE``.

    Returns:
        The index after the closing ``>``.

    Raises:
        ParseError: There is none.
    """
    quote, depth, at = "", 0, start
    while at < len(source):
        char = source[at]
        if quote:
            quote = "" if char == quote else quote
        elif source.startswith("<!--", at):
            closing = source.find("-->", at + 4)
            at = len(source) if closing < 0 else closing + 2
        elif char in "\"'":
            quote = char
        elif char == "[":
            depth += 1
        elif char == "]":
            depth = max(depth - 1, 0)
        elif char == ">" and depth == 0:
            return at + 1
        at += 1
    message = "a document type declaration that never closes"
    raise ET.ParseError(message)


def _protected_spans(
    text: str, kinds: tuple[tuple[str, str], ...] = _PROTECTED
) -> list[tuple[int, int]]:
    """Find the comments and CDATA sections, in one pass however many of them never close.

    A kind of section that opens once without closing cannot close later either, so it is not
    looked for again: the scan stays linear in the text's length.

    Args:
        text: XML text.
        kinds: How the sections looked for open and close.

    Returns:
        Each section's start and end index, in order; an opening without its end is no section.
    """
    spans: list[tuple[int, int]] = []
    nexts = dict.fromkeys(kinds, -1)
    at = 0
    while nexts:
        for kind in [kind for kind, found in nexts.items() if found < at]:
            nexts[kind] = text.find(kind[0], at)
            if nexts[kind] < 0:
                del nexts[kind]
        if not nexts:
            break
        kind = min(nexts, key=nexts.__getitem__)
        start = nexts[kind]
        end = text.find(kind[1], start + len(kind[0]))
        if end < 0:
            del nexts[kind]
            continue
        at = end + len(kind[1])
        spans.append((start, at))
    return spans


def _unprotected(text: str, blank: str, kinds: tuple[tuple[str, str], ...] = _PROTECTED) -> str:
    """Take the comments and CDATA sections out of XML text.

    Args:
        text: XML text.
        blank: What each of their characters becomes: ``" "`` keeps the other text's indexes,
            ``""`` drops them.
        kinds: How the sections taken out open and close.

    Returns:
        The text without them.
    """
    parts: list[str] = []
    last = 0
    for start, end in _protected_spans(text, kinds):
        parts.extend((text[last:start], blank * (end - start)))
        last = end
    parts.append(text[last:])
    return "".join(parts)


def _only_declarations(text: str) -> bool:
    """Tell whether text holds only entity declarations and parameter entity references.

    The first declaration without its closing ``>`` ends the scan: its text stays, so the answer
    is no, and nothing is read twice.

    Args:
        text: XML text without comments and CDATA sections.

    Returns:
        Whether nothing else but white space (and a byte order mark at either end) is left.
    """
    rest: list[str] = []
    at = 0
    while (opening := _DECLARATION_OPENING.search(text, at)) is not None:
        rest.append(_PARAMETER_REFERENCE.sub("", text[at : opening.start()]))
        at = opening.end()
        while (stop := _DECLARATION_STOP.search(text, at)) is not None and stop[0] != ">":
            closing = text.find(stop[0], stop.end())
            if closing < 0:
                return False
            at = closing + 1
        if stop is None:
            return False
        at = stop.end()
    rest.append(_PARAMETER_REFERENCE.sub("", text[at:]))
    return not "".join(rest).strip().strip("\ufeff")


def _expanded(text: str, expansion: Expansion, depth: int) -> str:
    """Replace the entity references outside comments and CDATA sections.

    Args:
        text: XML text.
        expansion: The file's entities and what expanding them has used.
        depth: How many entities this text is nested in.

    Returns:
        The text, each reference replaced or escaped to show as written.
    """
    parts: list[str] = []
    last = 0
    for start, end in _protected_spans(text):
        parts.extend((_replaced(text[last:start], expansion, depth), text[start:end]))
        last = end
    parts.append(_replaced(text[last:], expansion, depth))
    return "".join(parts)


def _replaced(text: str, expansion: Expansion, depth: int) -> str:
    """Replace the entity references in text that holds no comment or CDATA section.

    Args:
        text: XML text.
        expansion: The file's entities and what expanding them has used.
        depth: How many entities this text is nested in.

    Returns:
        The text, each reference replaced or escaped to show as written.
    """

    def one(match: re.Match[str]) -> str:
        """Write one reference: the entity's text, its character, or itself shown as text.

        Args:
            match: The reference.

        Returns:
            Its replacement.
        """
        name = match[1]
        value = expansion.entities.get(name)
        if name in _XML_PREDEFINED:
            return match[0]
        if value is None:
            character = html.entities.html5.get(f"{name};")
            if character is not None:
                return xml_escape(character)
            expansion.undefined.setdefault(name)
        elif depth >= _MAX_ENTITY_DEPTH:
            expansion.limits.setdefault(
                f"entities nested more than {_MAX_ENTITY_DEPTH} deep left as written"
            )
        elif len(value) > expansion.budget:
            expansion.limits.setdefault(f"entity expansion stopped at {_MAX_EXPANDED} characters")
        else:
            expansion.budget -= len(value)
            return _expanded(value, expansion, depth + 1)
        return f"&amp;{name};"

    return _REFERENCE.sub(one, text)
