"""What an argument's value means: ``null`` or blank text is not given, a number is clamped."""

from collections.abc import Mapping
from typing import Any

from exactdocs.bootstrap.serving.constants import WHOLE_NUMBER


def blank(value: object) -> bool:
    """Tell whether an argument's value means "not given": ``null`` or blank text.

    Args:
        value: The value sent.

    Returns:
        True for ``None`` and for a string with nothing but whitespace.
    """
    return value is None or (isinstance(value, str) and not value.strip())


def clamped(name: str, value: object, spec: Mapping[str, Any]) -> tuple[object, str | None]:
    """Clamp a whole number to the range its schema declares; text holding one is read first.

    Args:
        name: The argument.
        value: Its value as sent.
        spec: Its JSON schema, maybe an ``anyOf`` of an integer and ``null``.

    Returns:
        The value to validate (unchanged when it is no number or has no range), and a note when
        it was clamped.
    """
    bounds = _range(spec)
    if bounds is None or isinstance(value, bool):
        return value, None
    if isinstance(value, str) and WHOLE_NUMBER.fullmatch(value):
        value = int(value)
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    if not isinstance(value, int):
        return value, None  # left to validation
    low, high = bounds
    if high is not None and value > high:
        return high, f"{name} {value} is above the maximum of {high}: {high} was used."
    if low is not None and value < low:
        return low, f"{name} {value} is below the minimum of {low}: {low} was used."
    return value, None


def _range(spec: Mapping[str, Any]) -> tuple[int | None, int | None] | None:
    """Read the range of an integer argument from its JSON schema.

    Args:
        spec: The argument's schema; an integer may sit in an ``anyOf`` with ``null``.

    Returns:
        ``(minimum, maximum)``, either ``None`` when unbounded; ``None`` for no integer or no
        bound at all.
    """
    integer = next(
        (s for s in [spec, *spec.get("anyOf", [])] if s.get("type") == "integer"),
        None,
    )
    if integer is None or ("minimum" not in integer and "maximum" not in integer):
        return None
    return integer.get("minimum"), integer.get("maximum")
