"""Where the database is: the URL safe to show, and the SQLite file."""

from pathlib import Path
from urllib.parse import unquote, urlparse

from sqlalchemy.engine import URL
from sqlalchemy.ext.asyncio import AsyncEngine

from exactdocs.bootstrap.storage.constants import LIBSQL_TOKEN_KEY
from exactdocs.bootstrap.storage.database._engines._open import is_postgres


def shown_url(url: URL) -> str:
    """Render a database URL for a log line or an error, with every password hidden.

    ``hide_password`` covers the userinfo only; libpq also reads a ``password`` query key, and a
    libSQL server's URL carries its token as ``authToken``.

    Args:
        url: The database URL.

    Returns:
        The URL with ``***`` for the userinfo password and no ``password`` or ``authToken`` key.
    """
    hidden = ["password", LIBSQL_TOKEN_KEY]
    return url.difference_update_query(hidden).render_as_string(hide_password=True)


def database_file(engine: AsyncEngine) -> Path | None:
    """Return the file the engine's SQLite database lives in.

    Args:
        engine: The database engine.

    Returns:
        The path, or ``None`` for an in-memory database.
    """
    database = engine.url.database
    if is_postgres(engine) or not database or database == ":memory:":
        return None
    if database.startswith("file:"):  # the read-only engine's URI form
        return Path(unquote(urlparse(database).path))
    return Path(database)


def database_file_missing(engine: AsyncEngine) -> bool:
    """Tell, without connecting, whether the database file is gone.

    Connecting to a missing SQLite file would create an empty one, so probes ask this first.
    A PostgreSQL database has no file: always ``False``.

    Args:
        engine: The database engine.

    Returns:
        ``True`` when the engine has a file and it does not exist.
    """
    path = database_file(engine)
    return path is not None and not path.is_file()
