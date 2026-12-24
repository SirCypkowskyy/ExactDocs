"""A statement's parameters, as the driver can send them."""

from collections.abc import Mapping, Sequence
from typing import Any

type Parameters = Sequence[Any] | Mapping[str, Any]
"""A statement's parameters: positional (``?``) or named (``:name``)."""


def _value(value: object) -> object:
    """Adapt one parameter as ``sqlite3`` would: a ``memoryview`` (SQLAlchemy's BLOBs) is bytes.

    Args:
        value: The parameter.

    Returns:
        What the driver can send.
    """
    return bytes(value) if isinstance(value, memoryview) else value


def adapted(parameters: Parameters) -> Parameters:
    """Adapt a statement's parameters (``_value``), positional or named.

    Args:
        parameters: The parameters.

    Returns:
        The adapted parameters, of the same shape.
    """
    if isinstance(parameters, Mapping):
        return {name: _value(value) for name, value in parameters.items()}
    return [_value(value) for value in parameters]
