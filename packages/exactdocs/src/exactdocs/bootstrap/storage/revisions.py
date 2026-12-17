"""The Alembic history: its configuration, and how PostgreSQL runs the revisions.

SQLite's side of ``migrate`` stays in ``database.py`` with the file locks it needs.
"""

from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import Connection, text

from exactdocs.bootstrap.errors import StartupError
from exactdocs.bootstrap.storage.constants import (
    COLLATED_PREFIXES,
    MIGRATION_LOCK,
    MIGRATIONS,
    MIN_POSTGRES,
)


def alembic_config(location: Path = MIGRATIONS) -> Config:
    """Alembic configuration built in code; ``env.py`` reuses the connection it is given.

    Args:
        location: The migrations directory.

    Returns:
        The configuration.
    """
    config = Config()
    config.set_main_option("script_location", str(location).replace("%", "%%"))
    return config


def upgrade_postgres(connection: Connection, location: Path) -> None:
    """Run the revisions on PostgreSQL, one process at a time, then collate the text columns.

    Args:
        connection: A connection inside the migration's transaction.
        location: The Alembic revisions.

    Raises:
        StartupError: The server is older than PostgreSQL 14, or the database is not UTF8.
    """
    version = connection.exec_driver_sql("SHOW server_version_num").scalar_one()
    if int(version) < MIN_POSTGRES:
        message = f"PostgreSQL {version} is too old: ExactDocs needs PostgreSQL 14 or newer."
        raise StartupError(message)
    encoding = connection.exec_driver_sql("SHOW server_encoding").scalar_one()
    if encoding != "UTF8":
        message = (
            f"The PostgreSQL database is encoded in {encoding}: ExactDocs needs UTF8 "
            "(CREATE DATABASE ... ENCODING 'UTF8')."
        )
        raise StartupError(message)
    connection.exec_driver_sql(f"SELECT pg_advisory_xact_lock({MIGRATION_LOCK})")
    config = alembic_config(location)
    config.attributes["connection"] = connection
    command.upgrade(config, "head")
    _collate_by_code_point(connection)


def _collate_by_code_point(connection: Connection) -> None:
    """Give every text column of ExactDocs' tables the "C" collation, once.

    SQLite compares text byte by byte; a PostgreSQL database usually has a locale's collation
    (``en_US.utf8``), under which ``B`` sorts after ``a`` and listings would come out in another
    order. Revisions create plain ``Text`` columns, so this runs after every migration and only
    changes the columns that are not "C" yet (a new revision's, or every column of a new database),
    keeping their exact type (``varchar(n)`` too). A column a generated column or a view reads
    cannot change type and is left alone: give such a column ``Text(collation="C")`` in its
    revision, as ``0c4e8a2f6b19`` does.

    Args:
        connection: A connection inside the migration's transaction.
    """
    rows = connection.execute(
        text(
            "SELECT c.relname, a.attname, format_type(a.atttypid, a.atttypmod)"
            " FROM pg_attribute a"
            " JOIN pg_class c ON c.oid = a.attrelid"
            " JOIN pg_type t ON t.oid = a.atttypid"
            " WHERE c.relnamespace = current_schema()::regnamespace AND c.relkind = 'r'"
            " AND a.attnum > 0 AND NOT a.attisdropped AND a.attgenerated = ''"
            " AND t.typcategory = 'S'"
            " AND a.attcollation <> (SELECT oid FROM pg_collation WHERE collname = 'C'"
            "  AND collnamespace = 'pg_catalog'::regnamespace)"
            " AND left(c.relname, strpos(c.relname, '_')) = ANY(:prefixes)"
            # A column a generated column or a view reads cannot change type: those keep theirs.
            " AND NOT EXISTS (SELECT 1 FROM pg_depend d WHERE d.refobjid = a.attrelid"
            "  AND d.refobjsubid = a.attnum"
            "  AND (d.classid = 'pg_rewrite'::regclass"
            "  OR (d.classid = 'pg_attrdef'::regclass AND d.deptype = 'n')))"
            " ORDER BY c.relname, a.attnum"
        ),
        {"prefixes": list(COLLATED_PREFIXES)},
    ).all()
    preparer = connection.dialect.identifier_preparer
    for table, column, column_type in rows:
        connection.exec_driver_sql(
            f"ALTER TABLE {preparer.quote(table)} ALTER COLUMN {preparer.quote(column)}"
            f' TYPE {column_type} COLLATE "C"'
        )
