"""A DocBook file's text made safe to parse: its DOCTYPE stripped, its entities expanded here.

The XML parser never sees a document type declaration, so it can neither fetch an external
entity nor expand one: every ``&name;`` is replaced before parsing (and XML outside a DOCTYPE
cannot declare an entity). An internal entity the file's own DOCTYPE declares
(``<!ENTITY name "text">``) becomes its text, an HTML character entity (``&mdash;``) its
character. One that another file of the version declares comes from the version's index
(``_index``), before HTML's. Any other stays as written, and so does a ``SYSTEM`` entity (a file).
Expansion stops at ``_MAX_EXPANDED`` characters and ``_MAX_ENTITY_DEPTH`` levels.
"""

import html.entities
import re
from xml.etree import ElementTree as ET  # ruff: ignore[suspicious-xml-etree-import] - see parsed
from xml.sax.saxutils import escape as xml_escape

from exactdocs.ingestion.adapters.driven.markup._problems import capped
from exactdocs.ingestion.adapters.driven.markup.docbook._context import Context
from exactdocs.ingestion.adapters.driven.markup.docbook._index._entity_file import EntityFile
from exactdocs.ingestion.adapters.driven.markup.docbook._index._expansion import Expansion
from exactdocs.ingestion.adapters.driven.markup.docbook._index._lookup import Lookup
from exactdocs.ingestion.adapters.driven.markup.docbook._index._scan import (
    doctype,
    protected_spans,
    unprotected,
)
from exactdocs.ingestion.constants._markup import (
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
    _REFERENCE,
    _ROOTS,
    _XML_DECLARATION,
    _XML_ID,
    _XML_PREDEFINED,
)
from exactdocs.ingestion.models import NotThisMarkup


def parsed(source: str, context: Context, lookup: Lookup) -> ET.Element | NotThisMarkup:
    """Parse a DocBook file, its entities expanded and its element names without a namespace.

    DocBook 5 writes ``xml:id`` for DocBook 4's ``id``: every element that has one gets both.

    Args:
        source: The file's text.
        context: The conversion's context: its notes get what was not converted, its budget
            what expansion left.
        lookup: Finds the entities other files of the version declare.

    Returns:
        The root element (for a file of several, an element holding them), or why the file is
        no DocBook (no root element, a root DocBook does not have).

    Raises:
        ParseError: The text is not well-formed XML (real SGML, a broken file), or
            its DOCTYPE never closes, or it declares a second one.
    """
    text, expansion = _without_doctype(source, lookup)
    outside = unprotected(text, "")
    if _only_declarations(outside):
        return NotThisMarkup(reason="not DocBook: no root element")
    if _DOCTYPE_START.search(outside):
        message = "a second document type declaration"
        raise ET.ParseError(message)
    text = f"<{_FRAGMENT}>{_expanded(_XML_DECLARATION.sub('', text), expansion, 0)}</{_FRAGMENT}>"
    root = ET.fromstring(text)  # ruff: ignore[suspicious-xml-element-tree-usage] - no DOCTYPE
    for element in root.iter():
        element.tag = _NAMESPACE.sub("", element.tag) if isinstance(element.tag, str) else ""
        if name := element.get(_XML_ID):
            element.set("id", element.get("id") or name)
    tops = list(root)
    if not tops:
        return NotThisMarkup(reason="not DocBook: no root element")
    if tops[0].tag not in _ROOTS:
        return NotThisMarkup(reason=capped(f"not DocBook: root element <{tops[0].tag}>"))
    loose = (root.text or "").strip() or any((e.tail or "").strip() for e in tops)
    if len(tops) == 1 and not loose:
        root = tops[0]
    if expansion.undefined:
        undefined = ", ".join(expansion.undefined)
        context.notes.append(f"undefined entities left as written: {undefined}")
        context.notes.extend(lookup.index.unread.get(lookup.path, ()))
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


def _without_doctype(source: str, lookup: Lookup) -> tuple[str, Expansion]:
    """Cut the document type declaration out, keeping the internal entities it declares.

    Args:
        source: The file's text.
        lookup: Finds the entities other files of the version declare.

    Returns:
        The text without its DOCTYPE, and the expansion of its internal entities (first wins).
    """
    found = doctype(source)
    entities: dict[str, str] = {}
    if found is None:
        return source, Expansion(entities=entities, lookup=lookup)
    start, end, declared = found
    for match in _ENTITY_DECLARATION.finditer(declared):
        entities.setdefault(match[1], match[2] if match[2] is not None else match[3])
    return source[:start] + source[end:], Expansion(entities=entities, lookup=lookup)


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
    for start, end in protected_spans(text):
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
        if name in _XML_PREDEFINED:
            return match[0]
        value = expansion.entities.get(name)
        if value is None:
            value = expansion.lookup.entity(name)
        if isinstance(value, EntityFile):
            index = expansion.lookup.index
            if value.path not in index.paths or value.path in index.slow:
                expansion.undefined.setdefault(name)
        elif value is None:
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
