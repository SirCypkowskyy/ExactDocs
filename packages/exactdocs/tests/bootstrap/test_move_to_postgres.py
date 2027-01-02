"""``exactdocs move-to-postgresql`` (#698): a stopped SQLite instance moves into PostgreSQL.

The refusals that come before anything connects, the value conversion and the copy order run
everywhere. The copies themselves need PostgreSQL (``integration.POSTGRES``); the vector copy also
needs pgvector on that server (CI's ParadeDB has it).
"""

import errno
import math
import os
import sqlite3
import stat
import struct
from collections.abc import Iterator
from contextlib import closing
from dataclasses import dataclass
from datetime import UTC, datetime
from itertools import starmap
from pathlib import Path

import psycopg
import pytest
from pydantic import SecretStr
from sqlalchemy.engine import make_url

import integration
from databases import ADMIN_URL, PostgresDatabase, postgres_database
from exactdocs.bootstrap.cli import commands
from exactdocs.bootstrap.cli.move_to_postgres import (
    MoveError,
    _move,
    convert,
    copy_order,
    is_copied,
    move_to_postgres,
)
from exactdocs.bootstrap.cli.move_to_postgres._rows import _rowid
from exactdocs.bootstrap.container import Container, ReadOnlyContainer
from exactdocs.bootstrap.errors import StartupError
from exactdocs.bootstrap.secrets.box import FernetSecretBox
from exactdocs.bootstrap.secrets.constants import CREDENTIALS_KEY_PURPOSE, KEY_FILE
from exactdocs.bootstrap.settings import Settings
from exactdocs.bootstrap.storage import instance_lock
from exactdocs.bootstrap.storage.constants import MOVE_TARGET_PREFIXES
from exactdocs.bootstrap.storage.database import schema_head
from exactdocs.bootstrap.storage.instance_lock import instance_exclusively, instance_lock_path
from exactdocs.retrieval.adapters.driven.sqlite import SqliteChunkRepository
from exactdocs.retrieval.adapters.driven.sqlite_vectors import SqliteVectorIndex, unpack
from exactdocs.retrieval.adapters.driven.sqlite_vectors._rows import pack
from exactdocs.retrieval.models import (
    Chunk,
    ChunkId,
    ChunkSet,
    EmbeddingSpec,
    IndexedManifest,
    ManifestChunk,
)

KEY = "move-tests-secret-key-0123456789abcdefghij"
OTHER_KEY = "another-secret-key-0123456789abcdefghijkl"
UNREACHABLE = "postgresql://nobody@127.0.0.1:1/nothing"
"""No server listens there: a test that gets as far as connecting fails with "Cannot reach"."""
T0 = datetime(2026, 11, 7, 12, 0, tzinfo=UTC)
SPEC = EmbeddingSpec(profile_kind="openai", model="a", dimensions=3)
CHUNKS = 3
VECTORS = {0: (0.1, -2.5, 3.0e-7), 1: (1.0, 0.0, -1.0)}
"""Vectors of chunks 0 and 1; float32 values, so they compare exactly after the trip."""


@dataclass(frozen=True, slots=True, kw_only=True)
class Instance:
    """A stopped SQLite instance: its settings and its database file."""

    settings: Settings
    database: Path


@pytest.fixture
async def instance(tmp_path: Path) -> Instance:
    """A SQLite instance with a library, three chunks and a sealed credential, then stopped."""
    settings = Settings(data_dir=tmp_path / "data", database_url=None, secret_key=SecretStr(KEY))
    container = Container.build(settings)
    async with container.running(jobs=False):
        await _store_chunks(container)
    database = settings.data_dir / "exactdocs.db"
    with _sqlite(database) as db:
        db.execute(
            "INSERT INTO catalog_libraries (id, title, description, source_url, host, settings,"
            " title_edited, description_edited) VALUES"
            " ('/acme/x', 'X', '', 'https://example.com/acme/x', 'git', '{}', 1, 0)"
        )
        db.execute(
            "INSERT INTO catalog_library_logos VALUES ('/acme/x', 'd', 'image/png', ?, 'l', 'm')",
            (b"\x89PNG\x00\xff",),
        )
        db.execute(
            "INSERT INTO ingestion_library_credentials (library, sealed) VALUES ('/acme/x', ?)",
            (FernetSecretBox.from_secret(KEY, purpose=CREDENTIALS_KEY_PURPOSE).seal("token"),),
        )
    return Instance(settings=settings, database=database)


async def _store_chunks(container: Container) -> None:
    chunk_set = ChunkSet(
        blob_sha="b1",
        config_hash="cfg",
        chunks=tuple(
            Chunk(
                heading_path=(f"Heading {i}",),
                occurrence_index=0,
                content=f"retry_policy number {i}",
                content_hash=f"h{i}",
                anchor=f"a{i}",
            )
            for i in range(CHUNKS)
        ),
    )
    rows = [
        ManifestChunk(
            chunk_id=ChunkId(f"c{i}"),
            article_path="docs/a.md",
            position=i,
            total=CHUNKS,
            prev_chunk_id=None,
            next_chunk_id=None,
            tags=(),
            chunk_set=("b1", "cfg"),
        )
        for i in range(CHUNKS)
    ]
    manifest = IndexedManifest(
        manifest_id="m1", version_id="/acme/x/v1", library="/acme/x", indexed_at=T0
    )
    await SqliteChunkRepository(engine=container.engine).add(
        manifest, {("b1", "cfg"): chunk_set}, rows
    )


def _sqlite(database: Path) -> closing[sqlite3.Connection]:
    """Open the instance's file; ``with`` it to commit and close."""
    connection = sqlite3.connect(database, isolation_level=None)
    return closing(connection)


async def _with_vectors(instance: Instance) -> None:
    container = Container.build(instance.settings)
    async with container.running(jobs=False):
        vectors = SqliteVectorIndex(engine=container.engine)
        space = await vectors.create_space(SPEC, T0)
        await vectors.upsert(space.id, {("b1", "cfg", i): v for i, v in VECTORS.items()})
        await vectors.activate_space(space.id, T0)


@pytest.fixture
def target() -> Iterator[PostgresDatabase]:
    with postgres_database() as database:
        yield database


def _query(database: PostgresDatabase, statement: str) -> list[tuple[object, ...]]:
    url = make_url(database.url).set(drivername="postgresql")
    with psycopg.connect(url.render_as_string(hide_password=False)) as connection:
        return connection.execute(statement.encode()).fetchall()


def _execute(database: PostgresDatabase, statement: str) -> None:
    url = make_url(database.url).set(drivername="postgresql")
    with psycopg.connect(url.render_as_string(hide_password=False)) as connection:
        connection.execute(statement.encode())


def _tables(database: PostgresDatabase) -> list[str]:
    rows = _query(
        database,
        "SELECT relname FROM pg_class c WHERE relnamespace = current_schema()::regnamespace"
        " AND relkind = 'r'"
        # An extension's own tables (PostGIS's spatial_ref_sys, in ParadeDB's template1) are not
        # the move's.
        " AND NOT EXISTS (SELECT 1 FROM pg_depend d WHERE d.classid = 'pg_class'::regclass"
        "  AND d.objid = c.oid AND d.deptype = 'e')"
        " ORDER BY 1",
    )
    return list(starmap(str, rows))


# ---------------------------------------------------------------- conversion and order


@pytest.mark.parametrize(
    ("value", "data_type", "expected"),
    [
        (None, "boolean", None),
        (1, "boolean", True),
        (0, "boolean", False),
        (7, "integer", 7),
        (7.0, "bigint", 7),
        (3_000_000_000, "bigint", 3_000_000_000),
        (-(2**31), "integer", -(2**31)),
        (b"\x00\xff", "bytea", b"\x00\xff"),
        ("text in a blob", "bytea", b"text in a blob"),
        ("crème brûlée", "text", "crème brûlée"),
        (3, "text", "3"),
        ("v1", "character varying", "v1"),
    ],
)
def test_a_value_becomes_its_columns_type(value: object, data_type: str, expected: object) -> None:
    converted = convert(value, data_type)

    assert converted == expected
    assert type(converted) is type(expected)


@pytest.mark.parametrize(
    ("value", "data_type", "reason"),
    [
        ("a\x00b", "text", "NUL"),
        (2, "boolean", "for a boolean column"),
        ("yes", "boolean", "for a boolean column"),
        ("7", "integer", "for a integer column"),
        (1.5, "integer", "for a integer column"),
        (b"\xff", "text", "for a text column"),
        (2**31, "integer", "out of range for a integer column"),
        (-(2**31) - 1, "integer", "out of range"),
        (2**15, "smallint", "out of range"),
    ],
)
def test_a_value_that_does_not_fit_is_refused(value: object, data_type: str, reason: str) -> None:
    with pytest.raises(ValueError, match=reason):
        convert(value, data_type)


def test_tables_come_after_the_tables_they_reference() -> None:
    tables = dict.fromkeys(["b_child", "a_child", "parent", "grandchild", "alone"])
    references = [
        ("a_child", "parent"),
        ("b_child", "parent"),
        ("grandchild", "a_child"),
        ("parent", "parent"),  # itself: nothing to wait for
        ("a_child", "not_copied"),
    ]

    assert copy_order(tables, references) == [
        "alone",
        "parent",
        "a_child",
        "b_child",
        "grandchild",
    ]


def test_a_cycle_of_references_is_refused() -> None:
    with pytest.raises(MoveError, match="cycle"):
        copy_order(dict.fromkeys(["a", "b"]), [("a", "b"), ("b", "a")])


@pytest.mark.parametrize(
    ("name", "copied"),
    [
        ("catalog_libraries", True),
        ("retrieval_chunks", True),
        ("retrieval_embedding_spaces", True),
        ("alembic_version", False),
        ("sqlite_sequence", False),
        ("retrieval_search", False),
        ("retrieval_search_data", False),
        ("retrieval_search_next", False),
        ("retrieval_search_format", False),
        ("retrieval_vec_1", False),
    ],
)
def test_only_application_rows_are_copied_as_they_are(name: str, copied: bool) -> None:
    assert is_copied(name) is copied


def test_every_table_the_move_copies_is_one_it_finds_on_postgres(instance: Instance) -> None:
    # #821: a table PostgreSQL's side does not list fails every move, and only the integration
    # run would tell; this runs on SQLite, in every CI run.
    with _sqlite(instance.database) as db:
        names = [n for (n,) in db.execute("SELECT name FROM sqlite_master WHERE type = 'table'")]

    assert [n for n in names if is_copied(n) and not n.startswith(MOVE_TARGET_PREFIXES)] == []


def test_a_stored_vector_reads_back_exactly() -> None:
    vector = [0.1, -2.5, 3.0e-7, math.pi]
    expected = struct.unpack("<4f", struct.pack("<4f", *vector))  # float32 rounding

    assert unpack(pack(vector)) == expected
    with pytest.raises(ValueError, match="float32"):
        unpack(b"\x00\x00\x00")


# ---------------------------------------------------------------- refusals before connecting


async def test_the_source_must_be_a_sqlite_file(instance: Instance) -> None:
    settings = instance.settings.model_copy(update={"database_url": UNREACHABLE})

    with pytest.raises(MoveError, match="must be on a SQLite file"):
        await move_to_postgres(settings, UNREACHABLE)


async def test_the_target_must_be_postgresql(instance: Instance, tmp_path: Path) -> None:
    with pytest.raises(MoveError, match="must be a PostgreSQL database"):
        await move_to_postgres(instance.settings, f"sqlite:///{tmp_path / 'copy.db'}")


async def test_a_schema_behind_this_release_is_refused(instance: Instance) -> None:
    with _sqlite(instance.database) as db:
        db.execute("UPDATE alembic_version SET version_num = 'e7a4b1c9d2f6'")

    with pytest.raises(MoveError, match="upgrade it first"):
        await move_to_postgres(instance.settings, UNREACHABLE)


async def test_an_unfinished_job_is_refused(instance: Instance) -> None:
    with _sqlite(instance.database) as db:
        db.execute(
            "INSERT INTO ingestion_jobs (id, kind, library, state, done, total, problems,"
            " created_at) VALUES ('j1', 'import', '/acme/x', 'running', 0, 1, '[]', '2026')"
        )

    with pytest.raises(MoveError, match="1 jobs have not finished"):
        await move_to_postgres(instance.settings, UNREACHABLE)


async def test_a_key_that_does_not_open_the_credentials_is_refused(instance: Instance) -> None:
    settings = instance.settings.model_copy(update={"secret_key": SecretStr(OTHER_KEY)})

    with pytest.raises(MoveError, match="1 in ingestion_library_credentials"):
        await move_to_postgres(settings, UNREACHABLE)


async def test_an_unreachable_target_leaves_the_sqlite_instance_intact(instance: Instance) -> None:
    await _with_vectors(instance)
    with _sqlite(instance.database) as db:
        before = db.serialize()

    with pytest.raises(MoveError, match="Cannot reach"):
        await move_to_postgres(instance.settings, UNREACHABLE)

    with _sqlite(instance.database) as db:
        assert db.serialize() == before


async def test_the_previous_key_opens_what_it_sealed(instance: Instance) -> None:
    settings = instance.settings.model_copy(
        update={"secret_key": SecretStr(OTHER_KEY), "secret_key_previous": SecretStr(KEY)}
    )

    with pytest.raises(MoveError, match="Cannot reach"):  # past every check of the source
        await move_to_postgres(settings, UNREACHABLE)


async def test_the_key_file_of_the_data_directory_is_the_instances_key(
    instance: Instance,
) -> None:
    (instance.settings.data_dir / KEY_FILE).write_text(KEY + "\n", encoding="utf-8")
    (instance.settings.data_dir / KEY_FILE).chmod(0o600)
    settings = instance.settings.model_copy(update={"secret_key": None})

    with pytest.raises(MoveError, match="Cannot reach"):
        await move_to_postgres(settings, UNREACHABLE)


async def test_an_instance_without_a_key_is_refused(instance: Instance) -> None:
    settings = instance.settings.model_copy(update={"secret_key": None})

    with pytest.raises(MoveError, match="has no secret key"):
        await move_to_postgres(settings, UNREACHABLE)


async def test_a_running_server_keeps_the_move_out(instance: Instance) -> None:
    container = Container.build(instance.settings)
    async with container.running(jobs=False):
        with pytest.raises(MoveError, match="An ExactDocs process is using"):
            await move_to_postgres(instance.settings, UNREACHABLE)

    with pytest.raises(MoveError, match="Cannot reach"):  # stopped: the lock is free again
        await move_to_postgres(instance.settings, UNREACHABLE)


async def test_a_stdio_server_keeps_the_move_out(instance: Instance) -> None:
    reader = ReadOnlyContainer.build(instance.settings)
    async with reader.running():
        with pytest.raises(MoveError, match="An ExactDocs process is using"):
            await move_to_postgres(instance.settings, UNREACHABLE)


async def test_nothing_starts_on_the_instance_while_a_move_copies_it(instance: Instance) -> None:
    container = Container.build(instance.settings)
    with (
        instance_exclusively(instance.database),
        pytest.raises(StartupError, match="move-to-postgresql` is copying"),
    ):
        async with container.running(jobs=False):
            pass


def test_a_local_command_while_a_move_copies_says_so_without_a_traceback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    data = tmp_path / "data"
    data.mkdir()
    monkeypatch.setenv("EXACTDOCS_DATA_DIR", str(data))

    with instance_exclusively(data / "exactdocs.db"), pytest.raises(SystemExit) as stopped:
        commands.app(["reindex"], exit_on_error=False, result_action="return_value")

    assert isinstance(stopped.value.code, str)
    assert stopped.value.code.startswith("exactdocs: `exactdocs move-to-postgresql` is copying")


def test_the_lock_file_is_readable_by_every_user(tmp_path: Path) -> None:
    previous = os.umask(0o022)
    try:
        with instance_exclusively(tmp_path / "exactdocs.db"):
            pass
    finally:
        os.umask(previous)

    assert stat.S_IMODE(instance_lock_path(tmp_path / "exactdocs.db").stat().st_mode) == 0o644


def _mount_read_only(monkeypatch: pytest.MonkeyPatch) -> None:
    """Make every later attempt to open a file for writing fail as on a read-only mount."""
    real_open = os.open

    def open_on_a_read_only_mount(path: object, flags: int, *args: int) -> int:
        if flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT):
            raise OSError(errno.EROFS, os.strerror(errno.EROFS), str(path))
        return real_open(path, flags, *args)  # ty: ignore[invalid-argument-type]

    monkeypatch.setattr(instance_lock.os, "open", open_on_a_read_only_mount)


def test_on_a_read_only_mount_the_lock_is_taken_read_only(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    database = tmp_path / "exactdocs.db"
    instance_lock_path(database).touch()  # created before the volume became read-only
    _mount_read_only(monkeypatch)

    with (
        instance_exclusively(database),
        pytest.raises(instance_lock.InstanceInUseError),
        instance_exclusively(database),  # a second holder: the lock works read-only
    ):
        pass


def test_on_a_read_only_mount_without_a_lock_file_nobody_holds_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _mount_read_only(monkeypatch)

    with instance_exclusively(tmp_path / "exactdocs.db"):
        pass

    assert not instance_lock_path(tmp_path / "exactdocs.db").exists()


def test_a_table_without_rowid_is_read_without_one() -> None:
    with closing(sqlite3.connect(":memory:")) as db:
        db.execute("CREATE TABLE plain (id TEXT PRIMARY KEY)")
        db.execute("CREATE TABLE keyed (id TEXT PRIMARY KEY) WITHOUT ROWID")

        assert (_rowid(db, "plain"), _rowid(db, "keyed")) == ("rowid", "NULL")


async def test_rows_whose_parent_is_gone_are_refused_and_named(instance: Instance) -> None:
    await _with_vectors(instance)
    with _sqlite(instance.database) as db:  # foreign keys are off on a plain connection
        db.execute("INSERT INTO retrieval_vec_1 VALUES (999, ?)", (pack([0.0, 0.0, 0.0]),))

    with pytest.raises(
        MoveError, match=r"1 rows .* retrieval_vec_1 rowid 999 \(its retrieval_chunks row"
    ):
        await move_to_postgres(instance.settings, UNREACHABLE)


# ---------------------------------------------------------------- on PostgreSQL


@integration.POSTGRES
async def test_every_row_moves_with_its_ids_and_types(
    instance: Instance, target: PostgresDatabase
) -> None:
    with _sqlite(instance.database) as db:  # AUTOINCREMENT gave out IDs up to 7 once
        db.execute(
            "INSERT INTO retrieval_embedding_spaces (id, profile_kind, model, dimensions, metric,"
            " input_format, state, created_at) VALUES (4, 'openai', 'a', 3, 'cosine', 1,"
            " 'retired', '2026')"
        )
        db.execute("UPDATE sqlite_sequence SET seq = 7 WHERE name = 'retrieval_embedding_spaces'")
        db.execute(  # #821: the web UI's update-check switch, in a table without a domain prefix
            "INSERT INTO bootstrap_release_check VALUES (1, 0, '0.13.0', '2026-12-12T10:00+00:00')"
        )
        chunk_ids = [row[0] for row in db.execute("SELECT id FROM retrieval_chunks ORDER BY id")]

    summary = await move_to_postgres(instance.settings, target.url)

    assert summary.rows["retrieval_chunks"] == CHUNKS
    assert summary.rows["catalog_libraries"] == 1
    assert summary.search_entries == CHUNKS
    assert summary.search_error is None
    assert summary.key_source == "EXACTDOCS_SECRET_KEY"
    assert summary.target.endswith(f"/{target.name}")
    assert _query(target, "SELECT title_edited, description_edited FROM catalog_libraries") == [
        (True, False)
    ]
    assert _query(target, "SELECT data FROM catalog_library_logos") == [(b"\x89PNG\x00\xff",)]
    assert [r[0] for r in _query(target, "SELECT id FROM retrieval_chunks ORDER BY id")] == (
        chunk_ids
    )
    assert _query(target, "SELECT nextval('retrieval_chunks_id_seq')") == [(max(chunk_ids) + 1,)]
    assert _query(target, "SELECT nextval('retrieval_embedding_spaces_id_seq')") == [(8,)]
    assert _query(target, "SELECT count(*) FROM retrieval_search") == [(CHUNKS,)]
    assert _query(target, "SELECT count(*) FROM ingestion_library_credentials") == [(1,)]
    assert _query(target, "SELECT enabled, latest FROM bootstrap_release_check") == [
        (False, "0.13.0")
    ]


@integration.POSTGRES
async def test_a_database_with_dbos_tables_is_not_empty(
    instance: Instance, target: PostgresDatabase
) -> None:
    _execute(target, "CREATE SCHEMA dbos")

    with pytest.raises(MoveError, match="not empty: it already holds dbos"):
        await move_to_postgres(instance.settings, target.url)
    assert _tables(target) == []


@pytest.fixture
def latin1_target() -> Iterator[str]:
    """A database in LATIN1, which ExactDocs refuses: its URL."""
    admin = make_url(ADMIN_URL or "").set(drivername="postgresql")
    name = "exactdocs_test_move_latin1"
    with psycopg.connect(admin.render_as_string(hide_password=False), autocommit=True) as db:
        db.execute(f"DROP DATABASE IF EXISTS {name}".encode())
        db.execute(
            f"CREATE DATABASE {name} TEMPLATE template0 ENCODING 'LATIN1'"
            " LC_COLLATE 'C' LC_CTYPE 'C'".encode()
        )
    try:
        yield admin.set(database=name).render_as_string(hide_password=False)
    finally:
        with psycopg.connect(admin.render_as_string(hide_password=False), autocommit=True) as db:
            db.execute(f"DROP DATABASE IF EXISTS {name} WITH (FORCE)".encode())


@integration.POSTGRES
async def test_a_database_not_in_utf8_is_refused(instance: Instance, latin1_target: str) -> None:
    with pytest.raises(MoveError, match=r"encoded in LATIN1.*Nothing was written"):
        await move_to_postgres(instance.settings, latin1_target)


@integration.POSTGRES
async def test_a_failed_copy_leaves_the_database_empty(
    instance: Instance, target: PostgresDatabase
) -> None:
    with _sqlite(instance.database) as db:
        db.execute("UPDATE retrieval_chunks SET content = ? WHERE position = 2", ("a\x00b",))

    with pytest.raises(
        MoveError,
        match=r"retrieval_chunks\.content of the row with rowid \d+ cannot be copied: .*NUL",
    ):
        await move_to_postgres(instance.settings, target.url)
    assert _tables(target) == []

    with _sqlite(instance.database) as db:
        db.execute("UPDATE retrieval_chunks SET content = 'ab' WHERE position = 2")
    summary = await move_to_postgres(instance.settings, target.url)  # the same database again
    assert summary.rows["retrieval_chunks"] == CHUNKS


@integration.POSTGRES
async def test_vectors_move_into_pgvector(instance: Instance, target: PostgresDatabase) -> None:
    await _with_vectors(instance)

    summary = await move_to_postgres(instance.settings, target.url)

    assert (summary.vectors, summary.vectors_dropped) == (len(VECTORS), 0)
    analyzed = _query(
        target,
        "SELECT relname FROM pg_stat_user_tables WHERE last_analyze IS NOT NULL"
        " AND relname IN ('retrieval_chunks', 'retrieval_vec_1') ORDER BY 1",
    )
    assert analyzed == [("retrieval_chunks",), ("retrieval_vec_1",)]
    assert _query(target, "SELECT id, state FROM retrieval_embedding_spaces") == [(1, "active")]
    stored = _query(
        target,
        "SELECT c.position, v.embedding::text FROM retrieval_vec_1 v"
        " JOIN retrieval_chunks c ON c.id = v.chunk_key ORDER BY 1",
    )
    assert {int(str(position)): _float32(str(vector)) for position, vector in stored} == {
        i: struct.unpack("<3f", struct.pack("<3f", *v)) for i, v in VECTORS.items()
    }


def _float32(vector: str) -> tuple[float, ...]:
    """Read pgvector's text form (the shortest text of each float32) back as float32 values."""
    values = [float(x) for x in vector.strip("[]").split(",")]
    return struct.unpack(f"<{len(values)}f", struct.pack(f"<{len(values)}f", *values))


@pytest.fixture
def target_without_pgvector() -> Iterator[PostgresDatabase]:
    """A database without pgvector, owned by a role that may not create it."""
    with postgres_database(owner_without_createdb=True, without_extensions=("vector",)) as db:
        yield db


@integration.POSTGRES
async def test_without_pgvector_the_spaces_are_retired(
    instance: Instance, target_without_pgvector: PostgresDatabase
) -> None:
    await _with_vectors(instance)

    summary = await move_to_postgres(instance.settings, target_without_pgvector.url)

    assert (summary.vectors, summary.vectors_dropped) == (0, len(VECTORS))
    assert _query(target_without_pgvector, "SELECT state FROM retrieval_embedding_spaces") == [
        ("retired",)
    ]
    assert "retrieval_vec_1" not in _tables(target_without_pgvector)


@integration.POSTGRES
async def test_a_value_only_the_previous_key_opens_is_reported(
    instance: Instance, target: PostgresDatabase
) -> None:
    settings = instance.settings.model_copy(
        update={"secret_key": SecretStr(OTHER_KEY), "secret_key_previous": SecretStr(KEY)}
    )

    summary = await move_to_postgres(settings, target.url)

    assert summary.previous_key_needed


@integration.POSTGRES
async def test_ai_spend_past_two_to_the_31_moves_and_reads_back(
    instance: Instance, target: PostgresDatabase
) -> None:
    with _sqlite(instance.database) as db:  # the ledger's counters are bigint since #722
        db.execute(
            "INSERT INTO retrieval_ai_spend (scope_kind, scope_id, window_kind, window_start,"
            " input_tokens, output_tokens, usd_micros, local_tokens) VALUES"
            " ('instance', '', 'month', '2026-11', 5000000000, 2147483648, 3000000000,"
            " 4000000000)"
        )

    await move_to_postgres(instance.settings, target.url)

    assert _query(
        target,
        "SELECT input_tokens, output_tokens, usd_micros, local_tokens FROM retrieval_ai_spend",
    ) == [(5_000_000_000, 2_147_483_648, 3_000_000_000, 4_000_000_000)]
    assert _query(target, "SELECT version_num FROM alembic_version") == [(schema_head(),)]


@integration.POSTGRES
async def test_a_counter_too_large_for_its_column_names_table_and_column(
    instance: Instance, target: PostgresDatabase
) -> None:
    with _sqlite(instance.database) as db:  # an `integer` on PostgreSQL, 64 bits on SQLite
        db.execute(
            "INSERT INTO usage_daily_counts (day, account_id, token_id, library, operation,"
            " requests) VALUES ('2026-11-07', '', '', '', 'search', 3000000000)"
        )

    with pytest.raises(
        MoveError, match=r"usage_daily_counts\.requests .* 3000000000 is out of range"
    ):
        await move_to_postgres(instance.settings, target.url)
    assert _tables(target) == []


@integration.POSTGRES
async def test_text_sqlite_cannot_read_names_table_and_column(
    instance: Instance, target: PostgresDatabase
) -> None:
    with _sqlite(instance.database) as db:
        db.execute("UPDATE catalog_libraries SET description = CAST(X'FF' AS TEXT)")

    with pytest.raises(MoveError, match=r"Cannot read catalog_libraries .*'description'"):
        await move_to_postgres(instance.settings, target.url)
    assert _tables(target) == []


@integration.POSTGRES
async def test_emptiness_is_checked_again_under_the_migration_lock(
    instance: Instance, target: PostgresDatabase, monkeypatch: pytest.MonkeyPatch
) -> None:
    _execute(target, "CREATE TABLE catalog_libraries (id text)")  # as a process that got first

    async def looked_too_early(*_: object) -> None:
        return None

    monkeypatch.setattr(_move, "refuse_unless_empty", looked_too_early)

    with pytest.raises(MoveError, match="not empty: it already holds catalog_libraries"):
        await move_to_postgres(instance.settings, target.url)
    assert _tables(target) == ["catalog_libraries"]
