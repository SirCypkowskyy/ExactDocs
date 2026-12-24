"""ExactDocs' own database on a libSQL server (#474): SQLite's dialect over Turso's driver.

libSQL is the fork of SQLite behind Turso. A libSQL server (``sqld``, self-hosted, or a Turso
database) speaks SQL over HTTP: each connection is a stream on the server, kept from one request
to the next by a baton, so a transaction spans several statements as on a local file. Turso's
``turso-serverless`` is the DB-API driver for it (pure Python, the standard library's HTTP
client; the ``libsql-database`` extra), imported here only, and only once
``EXACTDOCS_DATABASE_URL`` names ``libsql://``.

The driver is synchronous. As aiosqlite does for ``sqlite3``, each connection runs on a thread
of its own (aiosqlite's ``Connection`` drives it), and SQLAlchemy's aiosqlite adaption makes it
async: ``LibsqlDialect`` is that dialect with another connect. It is SQLite's dialect, so every
SQLite adapter, revision and query of ExactDocs runs unchanged; it registers as
``sqlite+libsql``.

What ``Connection`` adds to the driver, so it behaves as ``sqlite3`` where ExactDocs relies on it:

- its errors are ``sqlite3``'s (``IntegrityError``, ``OperationalError`` ...), with the server's
  code as ``sqlite_errorcode`` where it sent one, so SQLAlchemy wraps them as it wraps SQLite's;
- a statement outside a transaction is sent once more when the server had dropped the stream for
  inactivity (the statement never ran): a pooled connection can idle longer than the server keeps
  a stream. Inside a transaction that error stands: the server rolled it back;
- ``create_function`` accepts the two functions SQLAlchemy registers on every connection and
  registers nothing (a server cannot call back into this process); any other is refused.

- ``_dialect``, ``_dbapi``: what SQLAlchemy loads.
- ``_connection``, ``_cursor``, ``_transaction``: the driver in the shape of ``sqlite3``.
- ``_driver``: the import of the driver, and its errors as ``sqlite3``'s.
- ``_parameters``: a statement's parameters. ``_url``: the server and token a URL names.
"""

from exactdocs.bootstrap.storage.libsql._dialect import LibsqlDialect
from exactdocs.bootstrap.storage.libsql._url import auth_token, server_url

__all__ = ["LibsqlDialect", "auth_token", "server_url"]
