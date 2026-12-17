"""Convert SQLite values to their PostgreSQL column types without silent loss."""

from exactdocs.bootstrap.storage.constants import MOVE_INTEGER_LIMITS


def convert(value: object, data_type: str) -> object:
    """Turn a value SQLite returned into one PostgreSQL stores in a column of ``data_type``.

    SQLite stores booleans as ``0`` and ``1``, and a column holds whatever was written to it;
    PostgreSQL wants its column's type, and its text cannot hold a NUL character.

    Args:
        value: The value from SQLite (``None``, ``int``, ``float``, ``str`` or ``bytes``).
        data_type: The PostgreSQL column's type (one of ``MOVE_COLUMN_TYPES``).

    Returns:
        The value to insert.

    Raises:
        ValueError: The value does not fit the column.
    """
    if value is None:
        return None
    if data_type == "boolean":
        converted = _boolean(value)
    elif data_type in MOVE_INTEGER_LIMITS:
        converted = integer(value)
        bound = MOVE_INTEGER_LIMITS[data_type]
        if converted is not None and not -bound <= converted < bound:
            message = f"{converted} is out of range for a {data_type} column"
            raise ValueError(message)
    elif data_type == "bytea":
        converted = as_bytes(value)
    else:
        converted = _text(value)
    if converted is None:
        message = f"{type(value).__name__} value {str(value)[:40]!r} for a {data_type} column"
        raise ValueError(message)
    return converted


def _boolean(value: object) -> bool | None:
    """Read SQLite's ``0`` or ``1`` as a boolean.

    Args:
        value: The stored value.

    Returns:
        The boolean, or ``None`` when it is neither.
    """
    if isinstance(value, int | float) and value in {0, 1}:
        return bool(value)
    return None


def integer(value: object) -> int | None:
    """Read a stored integer (a whole float too).

    Args:
        value: The stored value.

    Returns:
        The integer, or ``None`` when it is not one.
    """
    if isinstance(value, int) or (isinstance(value, float) and value.is_integer()):
        return int(value)
    return None


def as_bytes(value: object) -> bytes | None:
    """Read a stored BLOB (a text one as UTF-8).

    Args:
        value: The stored value.

    Returns:
        The bytes, or ``None`` when it is neither.
    """
    if isinstance(value, bytes):
        return value
    if isinstance(value, str):
        return value.encode()
    return None


def _text(value: object) -> str | None:
    """Read a stored text (a number as its text, as SQLite would compare it).

    Args:
        value: The stored value.

    Returns:
        The text, or ``None`` for a BLOB.

    Raises:
        ValueError: The text holds a NUL character, which PostgreSQL's text cannot.
    """
    if isinstance(value, str):
        if "\x00" in value:
            message = "PostgreSQL text cannot hold a NUL character"
            raise ValueError(message)
        return value
    if isinstance(value, int | float):
        return str(value)
    return None
