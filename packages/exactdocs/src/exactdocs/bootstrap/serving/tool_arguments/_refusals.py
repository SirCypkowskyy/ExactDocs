"""The refusal of an argument a tool does not have, naming the arguments it has."""

from collections.abc import Mapping, Sequence
from typing import Any


def unknown_arguments(
    tool: str,
    unknown: Sequence[str],
    properties: Mapping[str, Mapping[str, Any]],
    required: set[str],
) -> str:
    """Say which arguments the tool does not have, and which it has.

    Args:
        tool: The tool's name.
        unknown: The arguments it does not have, as sent.
        properties: Its arguments, with their schemas.
        required: The ones it requires.

    Returns:
        The message, naming each real argument, its type and whether it is required.
    """
    real = ", ".join(
        f"{name} ({_type_of(spec)}{', required' if name in required else ''})"
        for name, spec in properties.items()
    )
    names = ", ".join(repr(u[:64]) for u in unknown[:10])
    return f"invalid_arguments: {tool} has no argument {names}; its arguments are: {real}"


def _type_of(spec: Mapping[str, Any]) -> str:
    """Name an argument's JSON type for an error message.

    Args:
        spec: The argument's schema.

    Returns:
        Its type, or the types of its ``anyOf`` but ``null``, joined by ``|``.
    """
    if "type" in spec:
        return str(spec["type"])
    kinds = [str(s.get("type", "object")) for s in spec.get("anyOf", []) if s.get("type") != "null"]
    return " | ".join(kinds) or "any"
