"""Match table layouts and order inserts by foreign-key dependencies."""

import sqlite3
from collections.abc import Mapping, Sequence

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from exactdocs.bootstrap.cli.move_to_postgres._records.error import MoveError
from exactdocs.bootstrap.storage.constants import (
    MOVE_COLUMN_TYPES,
    MOVE_SKIPPED_PREFIXES,
    MOVE_SKIPPED_TABLES,
    MOVE_TARGET_PREFIXES,
)


async def target_columns(connection: AsyncConnection) -> dict[str, dict[str, str]]:
    """List the migrated database's ExactDocs tables to copy, with their columns' types.

    Generated columns (the search table's ``tsvector``) are computed by PostgreSQL, never copied.

    Args:
        connection: The PostgreSQL transaction, after the migration.

    Returns:
        Table to column to its type, in column order.

    Raises:
        MoveError: A column has a type this code does not know how to fill.
    """
    result = await connection.execute(
        text(
            "SELECT c.table_name, c.column_name, c.data_type"
            " FROM information_schema.columns c JOIN information_schema.tables t"
            " ON t.table_schema = c.table_schema AND t.table_name = c.table_name"
            " WHERE c.table_schema = current_schema() AND t.table_type = 'BASE TABLE'"
            " AND c.is_generated = 'NEVER'"
            " AND left(c.table_name, strpos(c.table_name, '_')) = ANY(:prefixes)"
            " ORDER BY c.table_name, c.ordinal_position"
        ),
        {"prefixes": list(MOVE_TARGET_PREFIXES)},
    )
    columns: dict[str, dict[str, str]] = {}
    for name, column_name, data_type in result:
        if name in MOVE_SKIPPED_TABLES:
            continue
        if data_type not in MOVE_COLUMN_TYPES:
            message = (
                f"{name}.{column_name} is of type {data_type}, which this ExactDocs cannot copy "
                "from SQLite: please report it."
            )
            raise MoveError(message)
        columns.setdefault(name, {})[column_name] = data_type
    return columns


async def references(connection: AsyncConnection) -> list[tuple[str, str]]:
    """List the foreign keys between the database's tables.

    Args:
        connection: The PostgreSQL transaction, after the migration.

    Returns:
        Each (referencing table, referenced table).
    """
    result = await connection.execute(
        text(
            "SELECT t.relname, p.relname FROM pg_constraint c"
            " JOIN pg_class t ON t.oid = c.conrelid JOIN pg_class p ON p.oid = c.confrelid"
            " WHERE c.contype = 'f' AND t.relnamespace = current_schema()::regnamespace"
        )
    )
    return [(str(child), str(parent)) for child, parent in result]


def copy_order(tables: Mapping[str, object], references: Sequence[tuple[str, str]]) -> list[str]:
    """Order the tables so each comes after every table it references.

    Ties are broken by name, so the order is always the same. A table referencing itself needs
    nothing first; a cycle between tables is refused (no ExactDocs revision makes one).

    Args:
        tables: The tables to copy (only the keys are read).
        references: Each (referencing table, referenced table); others are ignored.

    Returns:
        The tables, each after those it references.

    Raises:
        MoveError: Tables reference each other in a cycle.
    """
    needs = {name: set[str]() for name in tables}
    for child, parent in references:
        if child in needs and parent in needs and child != parent:
            needs[child].add(parent)
    order: list[str] = []
    while needs:
        ready = sorted(name for name, parents in needs.items() if not parents)
        if not ready:
            message = f"Tables reference each other in a cycle: {', '.join(sorted(needs))}."
            raise MoveError(message)
        for name in ready:
            del needs[name]
            order.append(name)
        for parents in needs.values():
            parents.difference_update(ready)
    return order


def is_copied(name: str) -> bool:
    """Tell whether a SQLite table's rows are copied as they are.

    Args:
        name: The table.

    Returns:
        ``False`` for SQLite's own tables, the search index (FTS5 and its shadow tables), the
        vector tables (copied apart) and the schema revision.
    """
    return name not in MOVE_SKIPPED_TABLES and not name.startswith(MOVE_SKIPPED_PREFIXES)


def compare_schemas(db: sqlite3.Connection, columns: Mapping[str, Mapping[str, str]]) -> None:
    """Refuse when the two databases do not hold the same tables and columns.

    Args:
        db: The SQLite snapshot.
        columns: The PostgreSQL tables to copy and their columns.

    Raises:
        MoveError: A table or a column is on one side only.
    """
    names = [
        name
        for (name,) in db.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
        if is_copied(name)
    ]
    differences = sorted(set(names) ^ set(columns))
    for name in sorted(set(names) & set(columns)):
        source = {row[1] for row in db.execute(f'PRAGMA table_info("{name}")')}
        differences += [f"{name}.{c}" for c in sorted(source ^ set(columns[name]))]
    if differences:
        message = (
            "The SQLite and PostgreSQL schemas differ at the same revision "
            f"({', '.join(differences[:5])}): the SQLite database was changed by hand, or this "
            "is a bug to report. Nothing was copied."
        )
        raise MoveError(message)
