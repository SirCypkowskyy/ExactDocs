"""Turso's driver, imported on use, and its errors as ``sqlite3``'s."""

import importlib
import sqlite3
from collections.abc import Generator
from contextlib import contextmanager
from types import ModuleType
from urllib.error import HTTPError

from exactdocs.bootstrap.storage.constants import LIBSQL_DRIVER_MODULE, LIBSQL_EXPIRED


def driver() -> ModuleType:
    """Import ``turso-serverless`` (the ``libsql-database`` extra), only now.

    Returns:
        The driver's module.
    """
    return importlib.import_module(LIBSQL_DRIVER_MODULE)


@contextmanager
def as_sqlite_errors() -> Generator[None]:
    """Raise the driver's errors as ``sqlite3``'s, with the server's code where it sent one.

    A driver error becomes the ``sqlite3`` error of the same DB-API class (``IntegrityError``,
    ``OperationalError`` ...), so SQLAlchemy wraps it as it wraps SQLite's.

    Yields:
        Nothing; the block runs inside.

    Raises:
        ProgrammingError: A parameter the protocol cannot carry (an infinite float, a type it
            does not know).
    """
    module = driver()
    try:
        yield
    except (TypeError, ValueError) as error:  # a parameter the protocol cannot carry
        raise sqlite3.ProgrammingError(str(error)) from error
    except module.Error as error:
        kind = getattr(sqlite3, type(error).__name__, sqlite3.DatabaseError)
        if not isinstance(kind, type) or not issubclass(kind, sqlite3.Error):
            kind = sqlite3.DatabaseError
        translated = kind(str(error))
        _close_responses(error)
        # The driver raises its DB-API error `from None`; the server's error stays its context.
        server = error.__context__
        for code in (getattr(server, "extended_code", None), getattr(server, "code", None)):
            if isinstance(code, str) and isinstance(number := getattr(sqlite3, code, None), int):
                translated.sqlite_errorcode = number
                translated.sqlite_errorname = code
                break
        raise translated from error


def _close_responses(error: BaseException) -> None:
    """Close the HTTP error responses behind a driver error, so none is left to the collector.

    The driver raises its error inside the handler of ``urllib``'s ``HTTPError``, which holds the
    response's body open until it is closed.

    Args:
        error: The driver's error.
    """
    seen: BaseException | None = error
    while seen is not None:
        if isinstance(seen, HTTPError):
            seen.close()
        seen = seen.__context__


def expired(error: sqlite3.Error) -> bool:
    """Tell whether the server refused a request because it had dropped the stream.

    Args:
        error: The translated error.

    Returns:
        ``True`` for an expired stream: the statement never ran.
    """
    return LIBSQL_EXPIRED in str(error).lower()
