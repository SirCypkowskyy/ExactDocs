"""How an SVG logo is parsed, with a DTD subset, entities and too many elements refused."""

from dataclasses import dataclass, field
from io import BytesIO
from typing import NoReturn
from xml.parsers import expat

from exactdocs.ingestion.constants import MAX_LOGO_SVG_ELEMENTS


class _RefusedSvgError(Exception):
    """An SVG logo is refused while it is parsed: a DTD subset, an entity or too many elements."""


@dataclass(slots=True, kw_only=True)  # conventions: allow-mutable-dataclass -- built while parsed
class SvgElement:
    """One element of an SVG being cleaned: its name, attributes and content."""

    name: str
    """``<namespace URI> <local name>``, or the bare local name of an element in no namespace."""
    attributes: dict[str, str]
    """Its attributes, their names written the same way."""
    content: list[SvgElement | str] = field(default_factory=list)
    """Its child elements and text, in document order."""


class _SvgReader:
    """Builds ``SvgElement``s from expat's events; refuses DTD subsets, entities and bulk."""

    def __init__(self) -> None:
        """Start with no element read."""
        self.roots: list[SvgElement] = []
        self.open: list[SvgElement] = []
        self.count = 0

    def start(self, name: str, attributes: dict[str, str]) -> None:
        """Open an element inside the one open now.

        Args:
            name: Its name, the namespace URI and the local name joined by a space.
            attributes: Its attributes, named the same way.

        Raises:
            _RefusedSvgError: The document has more than ``MAX_LOGO_SVG_ELEMENTS`` elements.
        """
        self.count += 1
        if self.count > MAX_LOGO_SVG_ELEMENTS:
            raise _RefusedSvgError
        element = SvgElement(name=name, attributes=dict(attributes))
        (self.open[-1].content if self.open else self.roots).append(element)
        self.open.append(element)

    def end(self, name: str) -> None:
        """Close the element open now.

        Args:
            name: Its name (expat checks it matches).
        """
        del name
        self.open.pop()

    def text(self, data: str) -> None:
        """Add text to the element open now.

        Args:
            data: The text, its references decoded.
        """
        if self.open:
            self.open[-1].content.append(data)

    def doctype(
        self, name: str, system_id: str | None, public_id: str | None, has_internal_subset: int
    ) -> None:
        """Accept a DOCTYPE that only names a DTD (never read); refuse one with a subset.

        Args:
            name: The document type's name.
            system_id: Its system identifier, if any.
            public_id: Its public identifier, if any.
            has_internal_subset: Whether it declares things itself (entities, attributes).

        Raises:
            _RefusedSvgError: It has an internal subset.
        """
        del name, system_id, public_id
        if has_internal_subset:
            raise _RefusedSvgError

    def refuse(self, *args: object) -> NoReturn:
        """Refuse an entity: declared, external, or referenced without a declaration.

        Args:
            args: What expat says about it.

        Raises:
            _RefusedSvgError: Always.
        """
        del args
        raise _RefusedSvgError


def parse_svg(data: bytes) -> SvgElement | None:
    """Parse an SVG's bytes, refusing every entity and any DTD subset before they are expanded.

    Expat reads the encoding the file declares (UTF-8 without one) and never reads an external
    DTD; comments and processing instructions (``xml-stylesheet``) are dropped.

    Args:
        data: The file's bytes.

    Returns:
        The root element; ``None`` for a document that is not well-formed, declares an entity or
        a DTD subset, references an entity XML does not predefine, or has more than
        ``MAX_LOGO_SVG_ELEMENTS`` elements.
    """
    reader = _SvgReader()
    parser = expat.ParserCreate(namespace_separator=" ")
    parser.buffer_text = True
    parser.StartElementHandler = reader.start
    parser.EndElementHandler = reader.end
    parser.CharacterDataHandler = reader.text
    parser.StartDoctypeDeclHandler = reader.doctype
    parser.EntityDeclHandler = reader.refuse
    parser.ExternalEntityRefHandler = reader.refuse
    parser.SkippedEntityHandler = reader.refuse
    try:
        parser.ParseFile(BytesIO(data))
    except expat.ExpatError, _RefusedSvgError:
        return None
    return reader.roots[0] if reader.roots else None
