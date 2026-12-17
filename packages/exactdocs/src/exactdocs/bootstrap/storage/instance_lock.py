"""The SQLite instance lock: who uses the database file right now (#698).

Every process that uses a SQLite database (the server, ``serve --stdio``, the local commands that
open it) holds a shared ``flock`` on a file next to it (``INSTANCE_LOCK_SUFFIX``) for as long as it
runs. ``exactdocs move-to-postgresql`` takes the same lock exclusively and without waiting: it
refuses while any process runs on the instance, and a process does not start while a move copies
it. The kernel drops the lock of a process that dies, so a crash never leaves a stale lock behind.
``flock`` locks per open file description, so two holders in one process exclude each other as two
processes do. A PostgreSQL, libSQL or in-memory database has no such file: nothing is locked.
"""

import contextlib
import fcntl
import logging
import os
from collections.abc import Generator
from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncEngine

from exactdocs.bootstrap.errors import StartupError
from exactdocs.bootstrap.storage.constants import (
    INSTANCE_LOCK_MODE,
    INSTANCE_LOCK_SUFFIX,
    READ_ONLY_ERRNOS,
)
from exactdocs.bootstrap.storage.database import database_file, is_libsql

logger = logging.getLogger(__name__)


class InstanceInUseError(RuntimeError):
    """Another process holds the instance lock in a way that excludes this one."""


def instance_lock_path(database: Path) -> Path:
    """Name the instance lock file of a SQLite database.

    Args:
        database: The database file.

    Returns:
        The lock file next to it.
    """
    return database.with_name(database.name + INSTANCE_LOCK_SUFFIX)


@contextlib.contextmanager
def using_instance(engine: AsyncEngine, *, required: bool = True) -> Generator[None]:
    """Hold the instance lock shared while this process uses the SQLite database.

    Args:
        engine: The database engine; nothing is locked unless it is a SQLite file.
        required: A lock file that cannot be opened stops the start; otherwise (a read-only
            process in a folder it may not write) it is logged and the process goes on unlocked.

    Yields:
        Nothing, while the lock is held.

    Raises:
        StartupError: A move to PostgreSQL holds the instance, or the lock file cannot be opened.
    """
    path = database_file(engine)
    if path is None or is_libsql(engine):
        yield
        return
    lock = instance_lock_path(path)
    try:
        descriptor = _open(lock)
    except OSError as exc:
        if required:
            message = (
                f"Cannot open {lock}, the lock every process using this database holds: "
                f"{exc.strerror or exc}. Run every ExactDocs command as the same user."
            )
            raise StartupError(message) from exc
        logger.warning("Cannot open %s (%s): running without the instance lock.", lock, exc)
        yield
        return
    try:
        try:
            fcntl.flock(descriptor, fcntl.LOCK_SH | fcntl.LOCK_NB)
        except BlockingIOError:
            message = (
                f"`exactdocs move-to-postgresql` is copying {path} (it holds {lock}): wait for it "
                "to finish, then start ExactDocs on PostgreSQL."
            )
            raise StartupError(message) from None
        yield
    finally:
        os.close(descriptor)  # releases the lock


@contextlib.contextmanager
def instance_exclusively(database: Path) -> Generator[None]:
    """Hold the instance lock exclusively: no other process uses the database meanwhile.

    Args:
        database: The SQLite database file.

    Yields:
        Nothing, while no other process can use the database.

    Raises:
        InstanceInUseError: A process uses the database (it holds the lock).
    """
    lock = instance_lock_path(database)
    try:
        descriptor = _open(lock)
    except FileNotFoundError:  # a read-only mount where no process ever created it
        logger.info("No %s on a read-only file system: no process can be using it.", lock)
        yield
        return
    except OSError as exc:
        message = f"Cannot open {lock}: {exc.strerror or exc}. Run as the instance's user."
        raise InstanceInUseError(message) from exc
    try:
        try:
            fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            message = (
                f"An ExactDocs process is using {database} (it holds {lock}): stop the server, "
                "every `serve --stdio` MCP client and any running local command, then try again."
            )
            raise InstanceInUseError(message) from None
        yield
    finally:
        os.close(descriptor)


def _open(lock: Path) -> int:
    """Open the lock file, creating it when missing; read-only if it cannot be written.

    It holds nothing, so it is created readable by everyone (0644): a process of another user
    (``serve --stdio``) that created it first must not keep the server out. A file or folder this
    process may not write, or a read-only mount, is opened read-only: ``flock`` needs no write
    access.

    Args:
        lock: The lock file.

    Returns:
        Its descriptor.

    Raises:
        OSError: It cannot be opened at all (missing on a read-only mount, another user's file
            that this one may not read...).
    """
    try:
        return os.open(lock, os.O_RDWR | os.O_CREAT | os.O_CLOEXEC, INSTANCE_LOCK_MODE)
    except OSError as exc:
        if exc.errno not in READ_ONLY_ERRNOS:
            raise
    return os.open(lock, os.O_RDONLY | os.O_CLOEXEC)
