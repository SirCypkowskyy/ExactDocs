"""Values as libSQL's HTTP API (Hrana) writes them."""

import base64
from collections.abc import Mapping
from typing import Any


def hrana_value(value: object) -> dict[str, object]:
    """Encode one argument as a Hrana value.

    Args:
        value: ``None``, an int, a float, a string or bytes.

    Returns:
        The value as the HTTP API takes it.
    """
    match value:
        case None:
            return {"type": "null"}
        case bool() | int():
            return {"type": "integer", "value": str(int(value))}
        case float():
            return {"type": "float", "value": value}
        case bytes():
            return {"type": "blob", "base64": base64.b64encode(value).decode("ascii")}
        case _:
            return {"type": "text", "value": str(value)}


def python_value(value: Mapping[str, Any]) -> object:
    """Decode one Hrana value of a result row.

    Args:
        value: The value as the HTTP API returns it.

    Returns:
        The Python value.
    """
    match value.get("type"):
        case "integer":
            return int(value["value"])
        case "float":
            return float(value["value"])
        case "text":
            return value["value"]
        case "blob":
            encoded = str(value["base64"])
            return base64.b64decode(encoded + "=" * (-len(encoded) % 4))
        case _:
            return None
