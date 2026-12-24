"""The engines on SQLite, PostgreSQL and libSQL. None of them connects before its first use.

- ``_open``: which kind of database the settings name, and which one an engine is on.
- ``_sqlite``, ``_read_only``, ``_spend_ledger``: the three ways a SQLite file is opened.
- ``_postgres``, ``_libsql``: the engines on a server.
- ``_connects``: SQLite connections that a cancelled caller leaves closed.
- ``_directory``: the data directory, created private.
- ``_errors``: a write turn that was not given.
"""

from exactdocs.bootstrap.storage.database._engines._errors import WriteTurnTimeoutError
from exactdocs.bootstrap.storage.database._engines._open import (
    is_libsql,
    is_postgres,
    open_database,
)
from exactdocs.bootstrap.storage.database._engines._spend_ledger import (
    open_spend_ledger_database,
    spend_ledger_authorizer,
)

__all__ = [
    "WriteTurnTimeoutError",
    "is_libsql",
    "is_postgres",
    "open_database",
    "open_spend_ledger_database",
    "spend_ledger_authorizer",
]
