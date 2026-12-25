"""The one database: data directory, engine and the single Alembic history.

Every domain keeps its tables in this database (prefixed ``catalog_``, ``retrieval_``, ...) and
its adapters receive the :class:`AsyncEngine`. Schema changes are Alembic revisions in
``migrations/versions``, owned by this package so no domain depends on another's schema.

The database is a SQLite file in the data directory (the default), PostgreSQL
(``EXACTDOCS_DATABASE_URL=postgresql+psycopg://...``), which several server processes can share,
or a libSQL server (``libsql://host``, #474: SQLite's dialect over ``libsql``).

- ``_engines``: open it on SQLite, PostgreSQL or libSQL, and how a write turn is taken there.
- ``_startup``: bring the schema to the head, then warn when a PostgreSQL connection loses its
  session between transactions. ``_turn``: one process at a time migrates a SQLite file.
- ``_schema``: the revision a database is at, and whether this build can read it.
- ``_location``: the URL that is safe to show, and the SQLite file.
- ``_pool``: the pool DBOS's system database uses.
"""

from exactdocs.bootstrap.storage.database._engines import (
    WriteTurnTimeoutError,
    is_libsql,
    is_postgres,
    open_database,
    open_spend_ledger_database,
    spend_ledger_authorizer,
)
from exactdocs.bootstrap.storage.database._location import (
    database_file,
    database_file_missing,
    shown_url,
)
from exactdocs.bootstrap.storage.database._pool import ClosingQueuePool
from exactdocs.bootstrap.storage.database._schema import (
    check_schema_is_current,
    current_revision,
    schema_head,
)
from exactdocs.bootstrap.storage.database._startup import migrate, warn_unless_session

__all__ = [
    "ClosingQueuePool",
    "WriteTurnTimeoutError",
    "check_schema_is_current",
    "current_revision",
    "database_file",
    "database_file_missing",
    "is_libsql",
    "is_postgres",
    "migrate",
    "open_database",
    "open_spend_ledger_database",
    "schema_head",
    "shown_url",
    "spend_ledger_authorizer",
    "warn_unless_session",
]
