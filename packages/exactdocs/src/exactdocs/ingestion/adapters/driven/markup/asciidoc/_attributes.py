"""Attribute lists of blocks, macros and includes (``[source,java]``)."""

import re

from exactdocs.ingestion.constants._asciidoc import _ATTRIBUTE_ITEM, _SHORTHAND


def attribute_list(text: str) -> tuple[list[str], dict[str, str]]:
    """Parse an attribute list: positional values and ``name=value`` pairs (quotes kept out).

    ``#id``, ``.role`` and ``%option`` shorthands of the first value become ``id``, ``role``
    and ``options``.

    Args:
        text: What is inside the brackets.

    Returns:
        The positional values and the named ones (names lowercased).
    """
    positional: list[str] = []
    named: dict[str, str] = {}
    for raw in _ATTRIBUTE_ITEM.findall(text + ","):
        item = raw.strip()
        name, equals, value = item.partition("=")
        if equals and re.fullmatch(r"[\w-]+", name.strip()):
            named[name.strip().lower()] = value.strip().strip("\"'")
            continue
        item = item.strip("\"'")
        if not positional and _SHORTHAND.match(item):
            style, *rest = re.split(r"(?=[#.%])", item)
            for part in rest:
                key = {"#": "id", ".": "role", "%": "options"}[part[0]]
                named[key] = f"{named[key]},{part[1:]}" if key in named else part[1:]
            item = style
        positional.append(item)
    return positional, named
