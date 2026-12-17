"""Lock the SQLite instance and validate a single read-only snapshot."""

import contextlib
import sqlite3
from collections.abc import Generator
from pathlib import Path

from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError

from exactdocs.bootstrap.cli.move_to_postgres._records.error import MoveError
from exactdocs.bootstrap.cli.move_to_postgres._records.key import Key
from exactdocs.bootstrap.cli.move_to_postgres._records.space import Space
from exactdocs.bootstrap.secrets.box import FernetSecretBox, read_key_file
from exactdocs.bootstrap.secrets.constants import KEY_FILE
from exactdocs.bootstrap.settings import Settings
from exactdocs.bootstrap.storage.constants import (
    MOVE_FOREIGN_KEY_ORPHANS_SHOWN,
    MOVE_SEALED_COLUMNS,
)
from exactdocs.bootstrap.storage.database import schema_head
from exactdocs.bootstrap.storage.instance_lock import InstanceInUseError, instance_exclusively
from exactdocs.ingestion.constants import UNFINISHED_JOBS_SQL
from exactdocs.retrieval.adapters.driven.vector_tables import vector_table
from exactdocs.retrieval.models import EmbeddingSpaceId, SpaceState
from exactdocs_kernel import SealedTextUnreadableError


@contextlib.contextmanager
def exclusively(source: Path) -> Generator[None]:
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


def source_file(settings: Settings) -> Path:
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


def instance_key(settings: Settings) -> Key:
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
        return Key(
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
    return Key(secret=secret, previous=previous, source=str(path))


@contextlib.contextmanager
def snapshot(source: Path) -> Generator[sqlite3.Connection]:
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


def check_source(db: sqlite3.Connection, source: Path) -> str:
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
        f"SELECT count(*) FROM ingestion_jobs WHERE {UNFINISHED_JOBS_SQL}"  # ruff: ignore[suspicious-sql-string-construction]
    ).fetchone()[0]
    if unfinished:
        message = (
            f"{unfinished} jobs have not finished (queued or running). Their durable steps live "
            "in jobs.sqlite, which a move does not carry over: start the SQLite instance, let "
            "them finish or cancel them (`exactdocs jobs cancel`), stop it, then move."
        )
        raise MoveError(message)
    return revision


def check_sealed(db: sqlite3.Connection, key: Key) -> bool:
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
        query = f'SELECT "{sealed_column}" FROM "{name}" WHERE "{sealed_column}" IS NOT NULL'  # ruff: ignore[suspicious-sql-string-construction]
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


def check_foreign_keys(db: sqlite3.Connection) -> None:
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


def live_spaces(db: sqlite3.Connection) -> list[Space]:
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
            count = db.execute(f'SELECT count(*) FROM "{name}"').fetchone()[0]  # ruff: ignore[suspicious-sql-string-construction]
            spaces.append(
                Space(id=EmbeddingSpaceId(int(space_id)), dimensions=int(dimensions), vectors=count)
            )
    return spaces
