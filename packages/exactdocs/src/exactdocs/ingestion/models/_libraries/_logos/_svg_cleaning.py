"""How an SVG logo is cleaned: only known elements and safe attributes are written back."""

from collections.abc import Iterator, Mapping
from html import escape

from exactdocs.ingestion.constants import MAX_LOGO_BYTES, MAX_LOGO_SVG_ELEMENTS
from exactdocs.ingestion.constants._models import (
    _SVG_ELEMENTS,
    _SVG_NAMESPACE,
    _UNSAFE_CSS,
    _XLINK_NAMESPACE,
    _XML_NAMESPACE,
)
from exactdocs.ingestion.models._libraries._logos._svg_reading import SvgElement, parse_svg


def clean_svg(data: bytes) -> bytes | None:
    """Rewrite an SVG so that, whatever shows it, it runs nothing and loads nothing.

    Only elements of ``_SVG_ELEMENTS`` in the SVG namespace are kept; any other is dropped with
    its content (scripts, ``foreignObject``, images, animations, metadata, editors' elements). Of
    the attributes, event handlers (``on*``) and attributes in another namespace go, and so does
    any value ``_UNSAFE_CSS`` matches (``url()`` to another document, ``javascript:``, imports,
    escapes); ``href`` (also SVG 1.1's ``xlink:href``) stays only as a ``#fragment`` of the same
    document. A ``<style>`` whose CSS ``_UNSAFE_CSS`` matches is dropped. A ``<use>`` that copies
    another ``<use>``, or copies more than ``MAX_LOGO_SVG_ELEMENTS`` elements in all, refuses the
    file (copies of copies multiply a small file into a drawing no browser finishes). The result
    is written anew, UTF-8, with the SVG namespace as the default one.

    Args:
        data: The file's bytes.

    Returns:
        The cleaned document; ``None`` when the file is refused (see ``parse_svg``), its root is
        not an SVG ``<svg>``, or the result is larger than ``MAX_LOGO_BYTES``.
    """
    root = parse_svg(data)
    if root is None or root.name != f"{_SVG_NAMESPACE} svg":
        return None
    for element in _svg_elements(root):  # visits the kept children as they are filtered
        element.attributes = _safe_attributes(element.attributes)
        element.content = [c for c in element.content if isinstance(c, str) or _kept_element(c)]
    if not _uses_bounded(root):
        return None
    cleaned = _write_svg(root).encode()
    return cleaned if len(cleaned) <= MAX_LOGO_BYTES else None


def _svg_elements(root: SvgElement) -> Iterator[SvgElement]:
    """Walk an element and everything inside it, without recursion (any depth).

    An element's children are read after it was yielded, so the caller may filter them first.

    Args:
        root: Where to start.

    Yields:
        Each element, parents before their children.
    """
    pending = [root]
    while pending:
        element = pending.pop()
        yield element
        pending.extend(c for c in reversed(element.content) if isinstance(c, SvgElement))


def _split_name(name: str) -> tuple[str, str]:
    """Split an expanded element or attribute name.

    Args:
        name: ``<namespace URI> <local name>`` or a bare local name.

    Returns:
        The namespace URI (empty for none) and the local name.
    """
    namespace, _, local = name.rpartition(" ")
    return namespace, local


def _kept_element(element: SvgElement) -> bool:
    """Tell whether an SVG logo keeps an element (its content is looked at later).

    Args:
        element: The element.

    Returns:
        True for an element of ``_SVG_ELEMENTS`` in the SVG namespace, a ``<style>`` only when
        its CSS is safe.
    """
    namespace, local = _split_name(element.name)
    if namespace != _SVG_NAMESPACE or local not in _SVG_ELEMENTS:
        return False
    css = "".join(c for c in element.content if isinstance(c, str))
    return local != "style" or not _UNSAFE_CSS.search(css)


def _safe_attributes(attributes: Mapping[str, str]) -> dict[str, str]:
    """Keep the attributes of an SVG element that can neither run nor load anything.

    Args:
        attributes: The element's attributes, by expanded name.

    Returns:
        The kept ones; an ``xlink:href`` kept becomes a plain ``href``.
    """
    kept: dict[str, str] = {}
    for name, value in attributes.items():
        namespace, local = _split_name(name)
        if local == "href" and namespace in {"", _XLINK_NAMESPACE}:
            target = value.strip()
            if target.startswith("#") and not _UNSAFE_CSS.search(target):
                kept["href"] = target
        elif (
            namespace in {"", _XML_NAMESPACE}
            and not local.lower().startswith("on")
            and not _UNSAFE_CSS.search(value)
        ):
            kept[name] = value
    return kept


def _uses_bounded(root: SvgElement) -> bool:
    """Tell whether the ``<use>`` elements of a cleaned SVG copy a bounded part of it.

    The work stops as soon as the bound is passed, so it is at most about twice the bound.

    Args:
        root: The cleaned document.

    Returns:
        False when a ``<use>`` copies another ``<use>`` (or itself), or the copies add up to more
        than ``MAX_LOGO_SVG_ELEMENTS`` elements.
    """
    use = f"{_SVG_NAMESPACE} use"
    by_id: dict[str, SvgElement] = {}
    uses: list[SvgElement] = []
    for element in _svg_elements(root):
        if key := element.attributes.get("id"):
            by_id.setdefault(key, element)
        if element.name == use:
            uses.append(element)
    copied = 0
    for element in uses:
        target = by_id.get(element.attributes.get("href", "").removeprefix("#"))
        for inside in _svg_elements(target) if target is not None else ():
            copied += 1
            if inside.name == use or copied > MAX_LOGO_SVG_ELEMENTS:
                return False
    return True


def _write_svg(root: SvgElement) -> str:
    """Write a cleaned SVG back as text, without recursion; the SVG namespace is the default.

    Args:
        root: The cleaned document's root.

    Returns:
        The document.
    """
    parts: list[str] = []
    pending: list[SvgElement | str] = [root]
    while pending:
        item = pending.pop()
        if isinstance(item, str):  # escaped text or a closing tag
            parts.append(item)
            continue
        local = _split_name(item.name)[1]
        written = [f' xmlns="{_SVG_NAMESPACE}"'] if item is root else []
        for name, value in item.attributes.items():
            namespace, attribute = _split_name(name)
            prefix = "xml:" if namespace == _XML_NAMESPACE else ""
            written.append(f' {prefix}{attribute}="{escape(value, quote=True)}"')
        parts.append(f"<{local}{''.join(written)}>")
        pending.append(f"</{local}>")
        pending.extend(
            escape(c, quote=False) if isinstance(c, str) else c for c in reversed(item.content)
        )
    return "".join(parts)
