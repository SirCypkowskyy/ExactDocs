"""What the server answers: rows, warnings and refusals."""

from collections.abc import Mapping

from redis.exceptions import AuthenticationError, NoPermissionError, RedisError, ResponseError

from exactdocs.retrieval.constants._search_servers import REDIS_MISSING_INDEX

type Row = dict[str, str]
"""One result of a query: its fields (and ``id``, the key, for ``FT.SEARCH``), decoded."""


def reply_text(value: object) -> str:
    """Decode a value of a reply (the client keeps replies as bytes).

    Args:
        value: Bytes or text.

    Returns:
        The text.
    """
    return value.decode("utf-8") if isinstance(value, bytes) else str(value)


def reply_value(reply: object, key: str) -> object:
    """Read one key of a reply map (RESP3), whose keys are bytes.

    Args:
        reply: The map.
        key: The key.

    Returns:
        Its value, or ``None``.
    """
    if not isinstance(reply, Mapping):
        return None
    return reply.get(key.encode(), reply.get(key))


def reply_items(value: object) -> list[object]:
    """Read a list of a reply.

    Args:
        value: The list (or nothing).

    Returns:
        Its items; none when it is not a list.
    """
    return list(value) if isinstance(value, list | tuple | set) else []


def reply_rows(reply: object) -> list[Row]:
    """Read the rows of an ``FT.SEARCH`` / ``FT.AGGREGATE`` / ``FT.HYBRID`` reply (RESP3).

    Args:
        reply: The reply.

    Returns:
        Each row's fields, decoded (``id`` too, for a search).
    """
    rows: list[Row] = []
    for result in reply_items(reply_value(reply, "results")):
        key = reply_value(result, "id")
        values = reply_value(result, "extra_attributes")
        if values is None:  # FT.HYBRID: the fields are the row itself; NOCONTENT: none
            values = {} if key is not None else result
        row = (
            {reply_text(k): reply_text(v) for k, v in values.items()}
            if isinstance(values, Mapping)
            else {}
        )
        if key is not None:
            row["id"] = reply_text(key)
        rows.append(row)
    return rows


def timed_out(reply: object) -> bool:
    """Tell whether a query ran out of time (it would answer with part of its results).

    Args:
        reply: The reply.

    Returns:
        True when a warning says so.
    """
    warnings = reply_items(reply_value(reply, "warning")) + reply_items(
        reply_value(reply, "warnings")
    )
    return any("timeout" in reply_text(w).lower() for w in warnings)


def _short(error: BaseException) -> str:
    """Return an error's message on one line, cut at 200 characters.

    Args:
        error: The error.

    Returns:
        The message.
    """
    return " ".join(str(error).split())[:200]


def failure_reason(error: BaseException) -> str:
    """Say briefly why Redis did not answer, never with a credential.

    Args:
        error: What the client raised.

    Returns:
        The kind of failure, with the server's own message for a refused command.
    """
    if isinstance(error, AuthenticationError):
        return "authentication failed: check username and password"
    if isinstance(error, NoPermissionError):
        return f"permission denied ({_short(error)})"
    if isinstance(error, ResponseError):
        return _short(error)
    if isinstance(error, RedisError):
        return f"{type(error).__name__}: {_short(error)}"
    return type(error).__name__


def index_missing(error: ResponseError) -> bool:
    """Tell whether the server refused a command because its index does not exist.

    Args:
        error: The refusal.

    Returns:
        True for a missing index.
    """
    message = str(error).lower()
    return any(m in message for m in REDIS_MISSING_INDEX)
