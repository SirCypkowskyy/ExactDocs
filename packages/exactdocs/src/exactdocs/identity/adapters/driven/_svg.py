"""The SVG half of provider icons: an SVG rebuilt from an allowlist (see ``icons``)."""

import re
from xml.etree import ElementTree as ET  # ruff: ignore[suspicious-xml-etree-import] - see _parse_svg

from exactdocs.identity.constants import (
    ICON_ALLOWED_PROPERTIES,
    ICON_ALLOWED_SVG_ELEMENTS,
    ICON_KEPT_TEXT_ELEMENTS,
    ICON_LOCAL_REFERENCE,
    ICON_SVG_NAMESPACE,
    ICON_UNSAFE_VALUE,
    ICON_XLINK_NAMESPACE,
    MAX_ICON_SVG_DEPTH,
)


def sanitised_svg(content: bytes) -> tuple[bytes, tuple[int | None, int | None]]:
    """Rebuild an SVG from the allowlist and read its absolute size, if it states one.

    Args:
        content: The file's bytes, which should be an SVG document.

    Returns:
        The rebuilt document (UTF-8), and its width and height (``None`` when not absolute).

    Raises:
        ValueError: Not an ``<svg>`` in the SVG namespace.
    """
    root = _parse_svg(content)
    if root.tag != f"{{{ICON_SVG_NAMESPACE}}}svg":
        message = f'an SVG icon\'s root must be <svg xmlns="{ICON_SVG_NAMESPACE}">'
        raise ValueError(message)
    clean = _clean(root, depth=0)
    if clean is None:  # never: the root is an allowed <svg>
        clean = ET.Element("svg", {"xmlns": ICON_SVG_NAMESPACE})
    size = (_pixels(clean.get("width")), _pixels(clean.get("height")))
    return ET.tostring(clean, encoding="unicode").encode(), size


def _parse_svg(content: bytes) -> ET.Element:
    """Parse the SVG's XML, refusing a DOCTYPE first.

    Without a DOCTYPE there are no entities to expand (no billion laughs, no external entity),
    which is all the standard library's parser would need guarding against; expat refuses
    anything that is not well-formed.

    Args:
        content: The file's bytes.

    Returns:
        The root element.

    Raises:
        ValueError: Not UTF-8, a DOCTYPE or an entity, or not well-formed XML.
    """
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        message = "the icon is not a PNG, a WebP or a UTF-8 SVG"
        raise ValueError(message) from None
    if re.search(r"<!\s*(DOCTYPE|ENTITY)", text, re.IGNORECASE):
        message = "an SVG icon may not have a DOCTYPE or entities"
        raise ValueError(message)
    try:
        return ET.fromstring(text)  # ruff: ignore[suspicious-xml-element-tree-usage] - no DOCTYPE
    except ET.ParseError:
        message = "the icon is not a PNG, a WebP or a well-formed SVG"
        raise ValueError(message) from None


def _clean(element: ET.Element, *, depth: int) -> ET.Element | None:
    """Copy an element, its allowed attributes and its allowed children.

    Args:
        element: The element of the parsed SVG.
        depth: How deep it is (the root is 0).

    Returns:
        The copy; ``None`` when the element is not allowed (it is dropped with its children).

    Raises:
        ValueError: The SVG nests deeper than ``MAX_ICON_SVG_DEPTH``.
    """
    if depth > MAX_ICON_SVG_DEPTH:
        message = f"the SVG icon nests deeper than {MAX_ICON_SVG_DEPTH} elements"
        raise ValueError(message)
    namespace, _, name = str(element.tag).rpartition("}")
    if namespace != f"{{{ICON_SVG_NAMESPACE}" or name not in ICON_ALLOWED_SVG_ELEMENTS:
        return None
    # Unqualified names, the root declaring SVG's namespace as the default: what browsers read.
    copy = ET.Element(name, {"xmlns": ICON_SVG_NAMESPACE} if depth == 0 else {})
    for attribute, value in element.attrib.items():
        if (kept := _attribute(attribute, value)) is not None:
            copy.set(*kept)
    if name in ICON_KEPT_TEXT_ELEMENTS and element.text:
        copy.text = element.text
    for child in element:
        if (cleaned := _clean(child, depth=depth + 1)) is not None:
            copy.append(cleaned)
    return copy


def _attribute(attribute: str, value: str) -> tuple[str, str] | None:
    """Return an attribute as it is kept, or ``None`` to drop it.

    ``href`` (plain or ``xlink:``) is kept, as plain ``href``, only when it points into the
    document itself (``#id``). ``style`` keeps its allowed properties with safe values. Any other
    attribute is kept when it is a presentation attribute of the allowlist (no namespace) with a
    safe value.

    Args:
        attribute: The attribute's name, ``{namespace}name`` when it has one.
        value: Its value.

    Returns:
        The name and value to keep, or ``None``.
    """
    if attribute in {"href", f"{{{ICON_XLINK_NAMESPACE}}}href"}:
        return ("href", value) if re.fullmatch(ICON_LOCAL_REFERENCE, value.strip()) else None
    if attribute == "style":
        kept = _style(value)
        return ("style", kept) if kept else None
    if attribute not in ICON_ALLOWED_PROPERTIES or not _safe(value):
        return None
    return attribute, value


def _style(value: str) -> str:
    """Keep the allowed properties of a ``style`` attribute whose values are safe.

    Args:
        value: The attribute's value (CSS declarations).

    Returns:
        The kept declarations, ``;``-separated; empty when none is kept.
    """
    kept = []
    for declaration in value.split(";"):
        name, colon, declared = declaration.partition(":")
        name, declared = name.strip(), declared.strip()
        if colon and name in ICON_ALLOWED_PROPERTIES and declared and _safe(declared):
            kept.append(f"{name}:{declared}")
    return ";".join(kept)


def _safe(value: str) -> bool:
    """Whether a presentation value refers to nothing outside the document and runs nothing.

    Args:
        value: The value.

    Returns:
        ``False`` for what ``ICON_UNSAFE_VALUE`` matches, or a ``url(...)`` other than
        ``url(#id)``.
    """
    if re.search(ICON_UNSAFE_VALUE, value, re.IGNORECASE):
        return False
    references = re.findall(r"url\(([^)]*)\)", value, re.IGNORECASE)
    if value.lower().count("url(") != len(references):
        return False  # an unclosed url(
    return all(
        re.fullmatch(ICON_LOCAL_REFERENCE, reference.strip().strip("'\"").strip())
        for reference in references
    )


def _pixels(value: str | None) -> int | None:
    """Read an absolute SVG length (``24``, ``24px``, ``24.5``) as whole pixels, rounded up.

    Args:
        value: The ``width`` or ``height`` attribute, if any.

    Returns:
        The pixels; ``None`` for a missing or relative length (``100%``, ``2em``).
    """
    if value is None or not (match := re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*(?:px)?\s*", value)):
        return None
    number = float(match.group(1))
    whole = int(number)
    return whole if number == whole else whole + 1
