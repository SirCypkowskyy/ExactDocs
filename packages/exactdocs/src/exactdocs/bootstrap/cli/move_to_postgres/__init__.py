"""``exactdocs move-to-postgresql``: a stopped SQLite instance moves into an empty PostgreSQL one.

Nothing is imported again (#698): the rows themselves are copied, so libraries, versions, chunks,
settings, accounts, sessions, API tokens, sealed credentials, job history, usage and AI spend all
come along with their IDs. Run with every ExactDocs process stopped; in order, it:

1. reads the SQLite database in one read transaction, so every check and every row comes from one
   consistent view of it;
2. refuses a database that is not at this build's schema head, an unfinished job (DBOS's step
   history in ``jobs.sqlite`` is not carried over: a finished job needs none of it), and a secret
   key that does not open every sealed value (the PostgreSQL instance must run with the same key);
3. refuses a PostgreSQL database that already holds ExactDocs tables or DBOS's schema;
4. in one PostgreSQL transaction: migrates the schema to the same head, copies every table in
   foreign-key order with its primary keys, converting SQLite's values to the column types
   (``0``/``1`` to booleans), sets every sequence past the copied IDs, copies each live embedding
   space's vectors when the database has pgvector (else retires the space, so a configured model
   embeds every version again), and compares every table's row count with the source's. Any
   failure rolls all of it back and leaves the database empty;
5. rebuilds the search index from the copied chunks, as ``exactdocs reindex`` does (FTS5's table
   cannot be copied: PostgreSQL has its own). If that fails, the data is in place and the summary
   says to run ``exactdocs reindex``.

The SQLite instance is never written to: it stays as it was, to go back to.
"""

from exactdocs.bootstrap.cli.move_to_postgres._move import move_to_postgres
from exactdocs.bootstrap.cli.move_to_postgres._records import MoveError, MoveSummary
from exactdocs.bootstrap.cli.move_to_postgres._schema import copy_order, is_copied
from exactdocs.bootstrap.cli.move_to_postgres._values import convert

__all__ = ["MoveError", "MoveSummary", "convert", "copy_order", "is_copied", "move_to_postgres"]
