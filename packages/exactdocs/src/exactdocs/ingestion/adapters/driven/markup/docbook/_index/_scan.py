"""Scan DocBook text for its comments, its DOCTYPE and its declarations, in linear time."""

from xml.etree import ElementTree as ET  # ruff: ignore[suspicious-xml-etree-import] - its error

from exactdocs.ingestion.adapters.driven.markup._includes import repository_path
from exactdocs.ingestion.adapters.driven.markup.docbook._index._declarations import Declarations
from exactdocs.ingestion.adapters.driven.markup.docbook._index._entity_file import EntityFile
from exactdocs.ingestion.constants import MAX_INCLUDES
from exactdocs.ingestion.constants._markup import (
    _COMMENT,
    _DECLARATION,
    _DOCTYPE_START,
    _PROTECTED,
)
from exactdocs.ingestion.models import check_time


def doctype(source: str) -> tuple[int, int, str] | None:
    """Find the document type declaration.

    Args:
        source: The file's text.

    Returns:
        Where it starts and ends, and its text after ``<!DOCTYPE`` without comments; None without
        one. One that never closes raises ``_declaration_end``'s error.
    """
    found = _DOCTYPE_START.search(unprotected(source, " "))
    if found is None:
        return None
    end = _declaration_end(source, found.end())
    # only comments go: an entity's value may hold a CDATA section
    return found.start(), end, unprotected(source[found.end() : end], "", (_COMMENT,))


def declarations(text: str, folder: str) -> Declarations:
    """Read the entities a DOCTYPE or a file of declarations declares; the first of a name counts.

    Args:
        text: The text, without comments.
        folder: The folder of the file it is in, which its file names are relative to.

    Returns:
        What it declares, and the first ``MAX_INCLUDES`` parameter entities it refers to.
    """
    entities: dict[str, str | EntityFile] = {}
    parameters: dict[str, EntityFile | None] = {}
    references: dict[str, None] = {}
    for match in _DECLARATION.finditer(text):
        check_time()
        if match["reference"]:
            if len(references) < MAX_INCLUDES:
                references.setdefault(match["reference"])
            continue
        file = None
        if match["file"]:
            named = match["file"][1:-1]
            file = EntityFile(named=named, path=repository_path(named, folder=folder))
        if match["parameter"]:
            parameters.setdefault(match["name"], file)
        else:
            entities.setdefault(match["name"], file or match["value"][1:-1])
    return Declarations(entities=entities, parameters=parameters, references=tuple(references))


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


def protected_spans(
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


def unprotected(text: str, blank: str, kinds: tuple[tuple[str, str], ...] = _PROTECTED) -> str:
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
    for start, end in protected_spans(text, kinds):
        parts.extend((text[last:start], blank * (end - start)))
        last = end
    parts.append(text[last:])
    return "".join(parts)
