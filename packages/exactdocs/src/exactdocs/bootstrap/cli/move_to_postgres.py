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

import contextlib
import logging
import sqlite3
from collections.abc import Generator, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from itertools import starmap
from pathlib import Path
from typing import Any, Literal

from pydantic import SecretStr
from sqlalchemy import (
    BigInteger,
    Boolean,
    Integer,
    LargeBinary,
    SmallInteger,
    String,
    Text,
    column,
    func,
    select,
    table,
    text,
)
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError, DBAPIError, SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine
from sqlalchemy.types import TypeEngine

from exactdocs.bootstrap.container import Container
from exactdocs.bootstrap.errors import StartupError
from exactdocs.bootstrap.secrets.box import FernetSecretBox, read_key_file
from exactdocs.bootstrap.secrets.constants import KEY_FILE
from exactdocs.bootstrap.settings import Settings
from exactdocs.bootstrap.storage.constants import (
    MIGRATION_LOCK,
    MIGRATIONS,
    MOVE_BATCH_BYTES,
    MOVE_BATCH_ROWS,
    MOVE_COLUMN_TYPES,
    MOVE_FOREIGN_KEY_ORPHANS_SHOWN,
    MOVE_INTEGER_LIMITS,
    MOVE_SEALED_COLUMNS,
    MOVE_SKIPPED_PREFIXES,
    MOVE_SKIPPED_TABLES,
    MOVE_TARGET_PREFIXES,
)
from exactdocs.bootstrap.storage.database import open_database, schema_head, shown_url
from exactdocs.bootstrap.storage.instance_lock import InstanceInUseError, instance_exclusively
from exactdocs.bootstrap.storage.revisions import upgrade_postgres
from exactdocs.ingestion.constants import UNFINISHED_JOBS_SQL
from exactdocs.retrieval.adapters.driven.postgres_vectors import PostgresVectorIndex
from exactdocs.retrieval.adapters.driven.sqlite_vectors import unpack
from exactdocs.retrieval.adapters.driven.vector_tables import vector_table
from exactdocs.retrieval.models import EmbeddingSpaceId, SpaceState
from exactdocs_kernel import DomainError, SealedTextUnreadableError

logger = logging.getLogger(__name__)


class MoveError(RuntimeError):
    """The move cannot be done; the message says why and what to do. Nothing was kept."""


@dataclass(frozen=True, slots=True, kw_only=True)
class MoveSummary:
    """What ``move_to_postgres`` did."""

    source: Path
    """The SQLite database that was read (and left as it was)."""
    target: str
    """The PostgreSQL database, its password hidden."""
    schema_revision: str
    """The schema revision of both."""
    rows: Mapping[str, int]
    """Rows copied, by table."""
    vectors: int
    """Vectors copied into pgvector."""
    vectors_dropped: int
    """Vectors not copied: the database has no pgvector; their spaces were retired."""
    search_entries: int | None
    """Chunks the rebuilt search index holds; ``None`` when the rebuild failed."""
    search_error: str | None
    """Why the search index could not be rebuilt: ``exactdocs reindex`` must run."""
    key_source: str
    """Where the secret key the PostgreSQL instance must use comes from."""
    previous_key_needed: bool
    """Some stored values open only with ``EXACTDOCS_SECRET_KEY_PREVIOUS``: keep it set too."""


@dataclass(frozen=True, slots=True, kw_only=True)
class _Key:
    """The instance's secret key, and where it comes from."""

    secret: str = field(repr=False)
    """The key."""
    previous: tuple[str, ...] = field(repr=False)
    """``EXACTDOCS_SECRET_KEY_PREVIOUS``, if set: values sealed with it still open."""
    source: str
    """``EXACTDOCS_SECRET_KEY``, or the key file's path."""


@dataclass(frozen=True, slots=True, kw_only=True)
class _Space:
    """A live embedding space of the SQLite database and its vectors."""

    id: EmbeddingSpaceId
    """The space."""
    dimensions: int
    """Its vectors' dimensions."""
    vectors: int
    """How many it holds."""


async def move_to_postgres(settings: Settings, url: str) -> MoveSummary:
    """Copy the stopped SQLite instance of ``settings`` into the empty PostgreSQL database ``url``.

    Args:
        settings: The SQLite instance's settings (its data directory and secret key).
        url: The PostgreSQL database, ``postgresql://`` or ``postgresql+psycopg://``.

    Returns:
        What was copied.

    Raises:
        MoveError: Something is refused or failed; nothing was kept in PostgreSQL.
    """
    source = _source_file(settings)
    key = _instance_key(settings)
    target = _target_settings(settings, url, key)
    try:
        engine = open_database(target)
    except StartupError as exc:
        raise MoveError(str(exc)) from exc
    where = shown_url(engine.url)
    try:
        with _exclusively(source), _snapshot(source) as db:
            revision = _check_source(db, source)
            previous_key_needed = _check_sealed(db, key)
            _check_foreign_keys(db)
            await _refuse_unless_empty(engine, target.dbos_system_schema)
            spaces = _live_spaces(db)
            with_vectors = bool(spaces) and await PostgresVectorIndex(engine=engine).available()
            rows = await _copy_into(
                engine, db, spaces, target.dbos_system_schema, with_vectors=with_vectors
            )
        tables = [*rows, *(vector_table(s.id) for s in spaces if with_vectors)]
        await _analyze(engine, tables)
    finally:
        await engine.dispose()
    entries, error = await _rebuild_search_index(target)
    copied = sum(s.vectors for s in spaces) if with_vectors else 0
    return MoveSummary(
        source=source,
        target=where,
        schema_revision=revision,
        rows=rows,
        vectors=copied,
        vectors_dropped=sum(s.vectors for s in spaces) - copied,
        search_entries=entries,
        search_error=error,
        key_source=key.source,
        previous_key_needed=previous_key_needed,
    )


async def _copy_into(
    engine: AsyncEngine,
    db: sqlite3.Connection,
    spaces: Sequence[_Space],
    dbos_schema: str,
    *,
    with_vectors: bool,
) -> dict[str, int]:
    """Run the copy in one PostgreSQL transaction; any failure rolls all of it back.

    Args:
        engine: The PostgreSQL database.
        db: The SQLite snapshot.
        spaces: The live embedding spaces of the SQLite database.
        dbos_schema: Where DBOS would keep its workflows.
        with_vectors: The database has pgvector: the vectors are copied.

    Returns:
        Rows copied, by table.

    Raises:
        MoveError: The copy failed; the database is empty again.
    """
    where = shown_url(engine.url)
    vectors = PostgresVectorIndex(engine=engine) if with_vectors else None
    try:
        async with engine.begin() as connection:
            return await _copy(connection, db, vectors, spaces, dbos_schema)
    except SQLAlchemyError as exc:
        message = (
            f"Copying into {where} failed: {_first_line(exc)}. Nothing was kept: the database "
            "is empty again."
        )
        raise MoveError(message) from exc
    except StartupError as exc:  # the server is too old, or the database not UTF8
        message = f"{exc} Nothing was written to {where}."
        raise MoveError(message) from exc


@contextlib.contextmanager
def _exclusively(source: Path) -> Generator[None]:
    """Hold the SQLite instance's lock exclusively for the whole move: no process may use it.

    Args:
        source: The database file.

    Yields:
        Nothing, while every other process stays away from the database.

    Raises:
        MoveError: A process (the server, ``serve --stdio``, a local command) is using it.
    """
    try:
        with instance_exclusively(source):
            yield
    except InstanceInUseError as exc:
        raise MoveError(str(exc)) from exc


def _source_file(settings: Settings) -> Path:
    """Return the instance's SQLite file, which must exist.

    Args:
        settings: The instance's settings.

    Returns:
        The database file.

    Raises:
        MoveError: The settings name no SQLite file, or it does not exist.
    """
    try:
        url = make_url(settings.effective_database_url)
    except ArgumentError as exc:
        message = "EXACTDOCS_DATABASE_URL is not a valid database URL."
        raise MoveError(message) from exc
    if url.drivername != "sqlite+aiosqlite" or not url.database or url.database == ":memory:":
        message = (
            "The instance to move must be on a SQLite file: run the command with the SQLite "
            "instance's settings (EXACTDOCS_DATA_DIR, and no EXACTDOCS_DATABASE_URL or one that "
            "names its SQLite file); the PostgreSQL database is the command's argument."
        )
        raise MoveError(message)
    path = Path(url.database)
    if not path.is_file():
        message = f"No ExactDocs database at {path}: set EXACTDOCS_DATA_DIR to the instance's."
        raise MoveError(message)
    return path


def _instance_key(settings: Settings) -> _Key:
    """Find the secret key the instance seals with: ``EXACTDOCS_SECRET_KEY`` or ``secret.key``.

    Args:
        settings: The instance's settings.

    Returns:
        The key.

    Raises:
        MoveError: There is none, or the key file is unusable.
    """
    previous = (
        (settings.secret_key_previous.get_secret_value(),) if settings.secret_key_previous else ()
    )
    if settings.secret_key:
        return _Key(
            secret=settings.secret_key.get_secret_value(),
            previous=previous,
            source="EXACTDOCS_SECRET_KEY",
        )
    path = settings.data_dir / KEY_FILE
    if not path.is_file():
        message = (
            f"The instance has no secret key: there is no {path} and EXACTDOCS_SECRET_KEY is not "
            "set. Set EXACTDOCS_SECRET_KEY to the key the instance ran with."
        )
        raise MoveError(message)
    try:
        secret = read_key_file(path)
    except ValueError as exc:  # fixed texts: they never repeat a key
        raise MoveError(str(exc)) from None
    return _Key(secret=secret, previous=previous, source=str(path))


def _target_settings(settings: Settings, url: str, key: _Key) -> Settings:
    """Return the PostgreSQL instance's settings: the same, on ``url``, with the same key.

    Args:
        settings: The SQLite instance's settings.
        url: The PostgreSQL database.
        key: The instance's secret key.

    Returns:
        The settings.

    Raises:
        MoveError: ``url`` is not a PostgreSQL URL.
    """
    try:
        backend = make_url(url).get_backend_name()
    except ArgumentError as exc:
        message = "The target is not a valid database URL (postgresql://user@host/database)."
        raise MoveError(message) from exc
    if backend != "postgresql":
        message = (
            f"The target must be a PostgreSQL database (postgresql://...), not {backend}: "
            "moving to another SQLite file is a copy of the data directory, and libSQL is not "
            "supported."
        )
        raise MoveError(message)
    return settings.model_copy(update={"database_url": url, "secret_key": SecretStr(key.secret)})


@contextlib.contextmanager
def _snapshot(source: Path) -> Generator[sqlite3.Connection]:
    """Open the SQLite file read-only, in one read transaction for the whole move.

    Args:
        source: The database file.

    Yields:
        The connection; every read sees the same database.

    Raises:
        MoveError: The file cannot be read as a SQLite database.
    """
    uri = f"{source.resolve().as_uri()}?mode=ro"
    try:
        connection = sqlite3.connect(uri, uri=True, isolation_level=None)
    except sqlite3.Error as exc:
        message = f"Cannot open {source}: {exc}."
        raise MoveError(message) from exc
    with contextlib.closing(connection):
        try:
            connection.execute("BEGIN")
            connection.execute("SELECT count(*) FROM sqlite_master").fetchone()  # the snapshot
        except sqlite3.Error as exc:
            message = f"Cannot read {source}: {exc}."
            raise MoveError(message) from exc
        yield connection


def _check_source(db: sqlite3.Connection, source: Path) -> str:
    """Refuse a database not at this build's head, or with jobs that have not finished.

    Args:
        db: The SQLite snapshot.
        source: Its file, for messages.

    Returns:
        Its schema revision.

    Raises:
        MoveError: It is not an ExactDocs database, not at the head, or has unfinished jobs.
    """
    try:
        row = db.execute("SELECT version_num FROM alembic_version").fetchone()
    except sqlite3.DatabaseError:
        row = None
    if row is None:
        message = f"{source} is not an ExactDocs database (it has no schema revision)."
        raise MoveError(message)
    revision, head = str(row[0]), schema_head()
    if revision != head:
        message = (
            f"{source} is at schema revision {revision}, and this ExactDocs moves revision "
            f"{head}. Move with the release the instance runs, or upgrade it first (start "
            "`exactdocs serve` of this release on it once, then stop it)."
        )
        raise MoveError(message)
    unfinished = db.execute(
        f"SELECT count(*) FROM ingestion_jobs WHERE {UNFINISHED_JOBS_SQL}"  # ruff: ignore[hardcoded-sql-expression]
    ).fetchone()[0]
    if unfinished:
        message = (
            f"{unfinished} jobs have not finished (queued or running). Their durable steps live "
            "in jobs.sqlite, which a move does not carry over: start the SQLite instance, let "
            "them finish or cancel them (`exactdocs jobs cancel`), stop it, then move."
        )
        raise MoveError(message)
    return revision


def _check_sealed(db: sqlite3.Connection, key: _Key) -> bool:
    """Refuse a key that does not open every sealed value: the new instance could not either.

    Args:
        db: The SQLite snapshot.
        key: The key the PostgreSQL instance will be told to use.

    Returns:
        Whether some values open only with the previous key (``EXACTDOCS_SECRET_KEY_PREVIOUS``).

    Raises:
        MoveError: Some sealed values do not open with it.
    """
    unreadable: dict[str, int] = {}
    previous_needed = False
    for name, sealed_column, purpose in MOVE_SEALED_COLUMNS:
        current = FernetSecretBox.from_secret(key.secret, purpose=purpose)
        boxes = [FernetSecretBox.from_secret(k, purpose=purpose) for k in key.previous]
        query = f'SELECT "{sealed_column}" FROM "{name}" WHERE "{sealed_column}" IS NOT NULL'  # ruff: ignore[hardcoded-sql-expression]
        for (sealed,) in db.execute(query):
            if _opens(current, str(sealed)):
                continue
            if any(_opens(box, str(sealed)) for box in boxes):
                previous_needed = True
            else:
                unreadable[name] = unreadable.get(name, 0) + 1
    if unreadable:
        counts = ", ".join(f"{count} in {name}" for name, count in sorted(unreadable.items()))
        message = (
            f"The secret key from {key.source} does not open every sealed credential ({counts}), "
            "and the PostgreSQL instance must run with the key that sealed them. Run the move "
            "with the key the SQLite instance runs with (EXACTDOCS_SECRET_KEY, else secret.key in "
            "its data directory; EXACTDOCS_SECRET_KEY_PREVIOUS for an older one)."
        )
        raise MoveError(message)
    return previous_needed


def _opens(box: FernetSecretBox, sealed: str) -> bool:
    """Tell whether a box opens a sealed text.

    Args:
        box: The box of one key and purpose.
        sealed: The sealed text.

    Returns:
        Whether it opens.
    """
    try:
        box.open(sealed)
    except SealedTextUnreadableError:
        return False
    return True


def _check_foreign_keys(db: sqlite3.Connection) -> None:
    """Refuse rows whose parent row is gone: PostgreSQL's foreign keys would reject them.

    SQLite checks foreign keys only on a connection that asks for them; a row written without
    (by hand, or by a tool) can point at nothing. The operator fixes or deletes those rows first.

    Args:
        db: The SQLite snapshot.

    Raises:
        MoveError: Some rows reference a missing parent.
    """
    orphans = db.execute("PRAGMA foreign_key_check").fetchall()
    if not orphans:
        return
    shown = ", ".join(
        f"{child} rowid {rowid} (its {parent} row is missing)"
        for child, rowid, parent, _ in orphans[:MOVE_FOREIGN_KEY_ORPHANS_SHOWN]
    )
    message = (
        f"{len(orphans)} rows of the SQLite database reference a row that does not exist: "
        f"{shown}. PostgreSQL would refuse them: delete or fix them in the SQLite database "
        "(with every process stopped), then move."
    )
    raise MoveError(message)


async def _refuse_unless_empty(engine: AsyncEngine, dbos_schema: str) -> None:
    """Refuse a database that holds ExactDocs tables or DBOS's schema already.

    Args:
        engine: The PostgreSQL database.
        dbos_schema: Where DBOS would keep its workflows (``EXACTDOCS_DBOS_SYSTEM_SCHEMA``).

    Raises:
        MoveError: It is not empty, or cannot be reached.
    """
    where = shown_url(engine.url)
    try:
        async with engine.connect() as connection:
            await _refuse_unless_empty_in(connection, dbos_schema)
    except SQLAlchemyError as exc:
        message = f"Cannot reach the PostgreSQL database {where}: {_first_line(exc)}."
        raise MoveError(message) from exc


async def _refuse_unless_empty_in(connection: AsyncConnection, dbos_schema: str) -> None:
    """Refuse a database that holds ExactDocs tables or DBOS's schema, as ``connection`` sees it.

    Args:
        connection: A connection to the PostgreSQL database.
        dbos_schema: Where DBOS would keep its workflows.

    Raises:
        MoveError: It is not empty.
    """
    found = list(
        (
            await connection.execute(
                text(
                    "SELECT c.relname FROM pg_class c"
                    " WHERE c.relnamespace = current_schema()::regnamespace"
                    " AND c.relkind IN ('r', 'p', 'v', 'm')"
                    " AND (c.relname = 'alembic_version'"
                    "  OR left(c.relname, strpos(c.relname, '_')) = ANY(:prefixes))"
                    " UNION ALL SELECT nspname FROM pg_namespace WHERE nspname = :dbos"
                    " ORDER BY 1 LIMIT 3"
                ),
                {"prefixes": list(MOVE_TARGET_PREFIXES), "dbos": dbos_schema},
            )
        ).scalars()
    )
    if found:
        where = shown_url(connection.engine.url)
        message = (
            f"The PostgreSQL database {where} is not empty: it already holds "
            f"{', '.join(found)}. Move into a new, empty database (CREATE DATABASE ... ENCODING "
            "'UTF8'); to start over after a move, drop that database and create it again."
        )
        raise MoveError(message)


def _live_spaces(db: sqlite3.Connection) -> list[_Space]:
    """List the embedding spaces whose vectors are stored, and how many each holds.

    Args:
        db: The SQLite snapshot.

    Returns:
        The spaces that are not retired and have a vector table.
    """
    tables = {name for (name,) in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    spaces = []
    for space_id, dimensions in db.execute(
        "SELECT id, dimensions FROM retrieval_embedding_spaces WHERE state != ? ORDER BY id",
        (SpaceState.RETIRED.value,),
    ).fetchall():
        name = vector_table(EmbeddingSpaceId(int(space_id)))
        if name in tables:
            count = db.execute(f'SELECT count(*) FROM "{name}"').fetchone()[0]  # ruff: ignore[hardcoded-sql-expression]
            spaces.append(
                _Space(
                    id=EmbeddingSpaceId(int(space_id)), dimensions=int(dimensions), vectors=count
                )
            )
    return spaces


async def _copy(
    connection: AsyncConnection,
    db: sqlite3.Connection,
    vectors: PostgresVectorIndex | None,
    spaces: Sequence[_Space],
    dbos_schema: str,
) -> dict[str, int]:
    """Migrate the empty database, copy every table and the vectors, and check the counts.

    Args:
        connection: The PostgreSQL transaction; it commits only if all of this succeeds.
        db: The SQLite snapshot.
        vectors: The vector store when the database has pgvector, else ``None``.
        spaces: The live embedding spaces of the SQLite database.
        dbos_schema: Where DBOS would keep its workflows.

    Returns:
        Rows copied, by table.

    Raises:
        MoveError: The two schemas differ, a value cannot be converted, or a count differs.
    """
    # The migration's own lock, taken first: a process that started meanwhile has either
    # migrated already (then the database is no longer empty) or waits for this commit.
    await connection.execute(text("SELECT pg_advisory_xact_lock(:lock)"), {"lock": MIGRATION_LOCK})
    await _refuse_unless_empty_in(connection, dbos_schema)
    await connection.run_sync(upgrade_postgres, MIGRATIONS)
    columns = await _target_columns(connection)
    order = copy_order(columns, await _references(connection))
    _compare_schemas(db, columns)
    rows: dict[str, int] = {}
    for name in order:
        rows[name] = await _copy_table(connection, db, name, columns[name])
    await _set_sequences(connection, db, columns)
    if vectors is not None:
        for space in spaces:
            await _copy_vectors(connection, db, vectors, space)
    elif spaces:  # no pgvector: the space is gone, and a configured model embeds again
        await connection.execute(
            text("UPDATE retrieval_embedding_spaces SET state = :retired WHERE state != :retired"),
            {"retired": SpaceState.RETIRED.value},
        )
    for name, count in rows.items():
        copied = await connection.scalar(select(func.count()).select_from(table(name)))
        if copied != count:
            message = f"{name} holds {copied} rows after the copy, not {count}."
            raise MoveError(message)
    return rows


async def _target_columns(connection: AsyncConnection) -> dict[str, dict[str, str]]:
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


async def _references(connection: AsyncConnection) -> list[tuple[str, str]]:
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


def _compare_schemas(db: sqlite3.Connection, columns: Mapping[str, Mapping[str, str]]) -> None:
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


async def _copy_table(
    connection: AsyncConnection, db: sqlite3.Connection, name: str, types: Mapping[str, str]
) -> int:
    """Copy one table's rows, a batch at a time, converting each value to its column's type.

    Args:
        connection: The PostgreSQL transaction.
        db: The SQLite snapshot.
        name: The table.
        types: Its columns and their PostgreSQL types.

    Returns:
        The rows copied.

    Raises:
        MoveError: A row cannot be read, or a value cannot be stored in its column.
    """
    names = list(types)
    insert = table(name, *(column(c, _column_type(types[c])) for c in names)).insert()
    listed = ", ".join(f'"{c}"' for c in names)
    query = f'SELECT {_rowid(db, name)}, {listed} FROM "{name}"'  # ruff: ignore[hardcoded-sql-expression]
    copied = 0
    for batch in _read(db, name, query):
        values = [_converted(name, types, row) for row in batch]
        try:
            await connection.execute(insert, values)
        except DBAPIError as exc:
            message = (
                f"Copying {name} into PostgreSQL failed: {_first_line(exc)}. Nothing was kept."
            )
            raise MoveError(message) from exc
        copied += len(values)
    return copied


def _rowid(db: sqlite3.Connection, name: str) -> Literal["rowid", "NULL"]:
    """Name what identifies a row in messages: its ``rowid``, none for ``WITHOUT ROWID``.

    Args:
        db: The SQLite snapshot.
        name: The table.

    Returns:
        ``rowid``, or ``NULL`` for a table without one.
    """
    try:
        db.execute(f'SELECT rowid FROM "{name}" LIMIT 0')  # ruff: ignore[hardcoded-sql-expression]
    except sqlite3.OperationalError:  # no such column: a WITHOUT ROWID table
        return "NULL"
    return "rowid"


def _read(db: sqlite3.Connection, name: str, query: str) -> Iterator[list[tuple[object, ...]]]:
    """Read a SQLite table's rows in batches; a row SQLite cannot hand over stops the move.

    Args:
        db: The SQLite snapshot.
        name: The table, for the message.
        query: The ``SELECT`` that reads it.

    Yields:
        Each batch of rows.

    Raises:
        MoveError: SQLite cannot read a row (text that is not UTF-8, a damaged page...).
    """
    try:
        yield from _batches(db.execute(query))
    except sqlite3.Error as exc:
        message = (
            f"Cannot read {name} from the SQLite database: {exc}. Fix or delete that row in the "
            "SQLite database (with every process stopped), then move again. Nothing was kept."
        )
        raise MoveError(message) from exc


def _converted(name: str, types: Mapping[str, str], row: Sequence[object]) -> dict[str, object]:
    """Convert one SQLite row (its ``rowid`` first) to the values of its PostgreSQL columns.

    Args:
        name: The table, for the message.
        types: Its columns and their PostgreSQL types, in the row's order.
        row: The ``rowid`` (``None`` for a ``WITHOUT ROWID`` table), then a value per column.

    Returns:
        Column to value.

    Raises:
        MoveError: A value does not fit its column; the message names the table, the column and
            the row.
    """
    rowid, *values = row
    where = "a row" if rowid is None else f"the row with rowid {rowid}"
    converted: dict[str, object] = {}
    for (column_name, data_type), value in zip(types.items(), values, strict=True):
        try:
            converted[column_name] = convert(value, data_type)
        except ValueError as exc:
            message = f"{name}.{column_name} of {where} cannot be copied: {exc}. Nothing was kept."
            raise MoveError(message) from exc
    return converted


def _column_type(data_type: str) -> TypeEngine[Any]:
    """Return SQLAlchemy's type for a PostgreSQL column type, for an insert's bound values.

    Args:
        data_type: One of ``MOVE_COLUMN_TYPES``.

    Returns:
        The type.
    """
    types: dict[str, type[TypeEngine[Any]]] = {
        "bigint": BigInteger,
        "boolean": Boolean,
        "bytea": LargeBinary,
        "character varying": String,
        "integer": Integer,
        "smallint": SmallInteger,
    }
    return types.get(data_type, Text)()


def _batches(rows: Iterator[tuple[object, ...]]) -> Iterator[list[tuple[object, ...]]]:
    """Group rows into batches of at most ``MOVE_BATCH_ROWS`` rows and about ``MOVE_BATCH_BYTES``.

    Args:
        rows: The rows, as SQLite returns them.

    Yields:
        Each batch.
    """
    batch: list[tuple[object, ...]] = []
    size = 0
    for row in rows:
        batch.append(row)
        size += sum(len(v) for v in row if isinstance(v, str | bytes))
        if len(batch) >= MOVE_BATCH_ROWS or size >= MOVE_BATCH_BYTES:
            yield batch
            batch, size = [], 0
    if batch:
        yield batch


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
        converted = _integer(value)
        bound = MOVE_INTEGER_LIMITS[data_type]
        if converted is not None and not -bound <= converted < bound:
            message = f"{converted} is out of range for a {data_type} column"
            raise ValueError(message)
    elif data_type == "bytea":
        converted = _bytes(value)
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


def _integer(value: object) -> int | None:
    """Read a stored integer (a whole float too).

    Args:
        value: The stored value.

    Returns:
        The integer, or ``None`` when it is not one.
    """
    if isinstance(value, int) or (isinstance(value, float) and value.is_integer()):
        return int(value)
    return None


def _bytes(value: object) -> bytes | None:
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


async def _set_sequences(
    connection: AsyncConnection, db: sqlite3.Connection, columns: Mapping[str, Mapping[str, str]]
) -> None:
    """Make every sequence hand out IDs above the copied ones, and above SQLite's ``AUTOINCREMENT``.

    A table with ``AUTOINCREMENT`` never reuses the ID of a deleted row; ``sqlite_sequence`` holds
    the highest it gave out, which may be above any row left.

    Args:
        connection: The PostgreSQL transaction.
        db: The SQLite snapshot.
        columns: The tables copied and their columns.
    """
    try:
        given = dict(db.execute("SELECT name, seq FROM sqlite_sequence").fetchall())
    except sqlite3.OperationalError:  # no table has AUTOINCREMENT
        given = {}
    for name, types in columns.items():
        for column_name, data_type in types.items():
            if data_type not in MOVE_INTEGER_LIMITS:
                continue
            sequence = await connection.scalar(
                text("SELECT pg_get_serial_sequence(:table, :column)"),
                {"table": name, "column": column_name},
            )
            if sequence is None:
                continue
            highest = await connection.scalar(
                select(func.coalesce(func.max(column(column_name)), 0)).select_from(table(name))
            )
            following = max(int(highest or 0), int(given.get(name) or 0)) + 1
            await connection.execute(
                text("SELECT setval(:sequence, :next, false)"),
                {"sequence": sequence, "next": following},
            )


async def _copy_vectors(
    connection: AsyncConnection, db: sqlite3.Connection, vectors: PostgresVectorIndex, space: _Space
) -> None:
    """Create a live space's pgvector table and copy its vectors (float32, exactly).

    Args:
        connection: The PostgreSQL transaction; the space's row is already copied.
        db: The SQLite snapshot.
        vectors: The PostgreSQL vector store.
        space: The space.

    Raises:
        MoveError: A stored vector is damaged, or the table holds another count afterwards.
    """
    await vectors.create_table(connection, space.id, space.dimensions)
    name = vector_table(space.id)
    query = f'SELECT chunk_key, embedding FROM "{name}"'  # ruff: ignore[hardcoded-sql-expression]
    for batch in _read(db, name, query):
        try:
            rows = list(starmap(_vector_row, batch))
        except ValueError as exc:
            message = f"A vector of {name} cannot be copied: {exc}."
            raise MoveError(message) from exc
        await vectors.insert_rows(connection, space.id, rows)
    copied = await connection.scalar(select(func.count()).select_from(table(name)))
    if copied != space.vectors:
        message = f"{name} holds {copied} vectors after the copy, not {space.vectors}."
        raise MoveError(message)


def _vector_row(key: object, blob: object) -> tuple[int, tuple[float, ...]]:
    """Read one row of a SQLite vector table.

    Args:
        key: The chunk's row ID.
        blob: Its vector, float32 values.

    Returns:
        The row ID and the vector.

    Raises:
        ValueError: The row is not an ID and a whole number of float32 values.
    """
    chunk, stored = _integer(key), _bytes(blob)
    if chunk is None or stored is None:
        message = f"chunk {key!r} has no stored vector"
        raise ValueError(message)
    return chunk, unpack(stored)


async def _analyze(engine: AsyncEngine, tables: Sequence[str]) -> None:
    """Give the planner the copied tables' statistics now, not when autovacuum gets to them.

    Freshly filled tables have none, and a search's joins were planned badly without them (see
    ``_PG_VECTOR_ANALYZE`` in ``retrieval.constants``). A failure only costs speed until
    autovacuum runs: it is logged, and the move stands.

    Args:
        engine: The PostgreSQL database, after the copy's commit.
        tables: The tables copied, vector tables included.
    """
    try:
        async with engine.begin() as connection:
            preparer = connection.dialect.identifier_preparer
            for name in tables:
                await connection.exec_driver_sql(f"ANALYZE {preparer.quote(name)}")
    except SQLAlchemyError as exc:
        logger.warning("ANALYZE of the copied tables failed; autovacuum will: %s", exc)


async def _rebuild_search_index(settings: Settings) -> tuple[int | None, str | None]:
    """Build the search index of the copied chunks, as ``exactdocs reindex`` would.

    The container starts as every command's does (choosing ``pg_search`` when the database has
    it), without its job worker. Its failure keeps the copied data: only the index is missing.

    Args:
        settings: The PostgreSQL instance's settings.

    Returns:
        The chunks indexed, or ``None`` and why it failed.
    """
    try:
        container = Container.build(settings)
        async with container.running(jobs=False):
            rebuilt = await container.retrieval.rebuild_search_index()
    except (StartupError, DomainError, SQLAlchemyError, OSError, RuntimeError) as exc:
        return None, _first_line(exc)
    return rebuilt.entries, None


def _first_line(error: BaseException) -> str:
    """Return an error's first line: a driver's own detail lines stay out of the message.

    Args:
        error: The error.

    Returns:
        Its first line.
    """
    cause = getattr(error, "orig", None) or error
    lines = str(cause).strip().splitlines()
    return lines[0] if lines else type(cause).__name__
