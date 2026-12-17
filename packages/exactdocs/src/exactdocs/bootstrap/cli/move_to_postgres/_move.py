"""Coordinate the stopped instance move and rebuild search after commit."""

from sqlalchemy.exc import SQLAlchemyError

from exactdocs.bootstrap.cli.move_to_postgres._records.error import MoveError
from exactdocs.bootstrap.cli.move_to_postgres._records.summary import MoveSummary
from exactdocs.bootstrap.cli.move_to_postgres._source import (
    check_foreign_keys,
    check_sealed,
    check_source,
    exclusively,
    instance_key,
    live_spaces,
    snapshot,
    source_file,
)
from exactdocs.bootstrap.cli.move_to_postgres._target import (
    analyze,
    first_line,
    refuse_unless_empty,
    target_settings,
)
from exactdocs.bootstrap.cli.move_to_postgres._transaction import copy_into
from exactdocs.bootstrap.container import Container
from exactdocs.bootstrap.errors import StartupError
from exactdocs.bootstrap.settings import Settings
from exactdocs.bootstrap.storage.database import open_database, shown_url
from exactdocs.retrieval.adapters.driven.postgres_vectors import PostgresVectorIndex
from exactdocs.retrieval.adapters.driven.vector_tables import vector_table
from exactdocs_kernel import DomainError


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
    source = source_file(settings)
    key = instance_key(settings)
    target = target_settings(settings, url, key)
    try:
        engine = open_database(target)
    except StartupError as exc:
        raise MoveError(str(exc)) from exc
    where = shown_url(engine.url)
    try:
        with exclusively(source), snapshot(source) as db:
            revision = check_source(db, source)
            previous_key_needed = check_sealed(db, key)
            check_foreign_keys(db)
            await refuse_unless_empty(engine, target.dbos_system_schema)
            spaces = live_spaces(db)
            with_vectors = bool(spaces) and await PostgresVectorIndex(engine=engine).available()
            rows = await copy_into(
                engine, db, spaces, target.dbos_system_schema, with_vectors=with_vectors
            )
        tables = [*rows, *(vector_table(s.id) for s in spaces if with_vectors)]
        await analyze(engine, tables)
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
        return None, first_line(exc)
    return rebuilt.entries, None
