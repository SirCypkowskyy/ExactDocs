"""Snapshot SQLite and write a checksummed archive atomically."""

import contextlib
import hashlib
import json
import os
import shutil
import sqlite3
import tarfile
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path

from exactdocs import __version__
from exactdocs.bootstrap.cli.backup._created import BackupSummary
from exactdocs.bootstrap.cli.backup._database import database_path, revision_of
from exactdocs.bootstrap.cli.backup._error import BackupError
from exactdocs.bootstrap.cli.constants import (
    BACKUP_FORMAT,
    COPY_CHUNK_BYTES,
    DATABASE_MEMBER,
    MANIFEST_MEMBER,
    PRIVATE_FILE_MODE,
    STAGING_PREFIX,
    STALE_STAGING_SECONDS,
)
from exactdocs.bootstrap.constants import JOBS_FILE, KNOWN_HOSTS_FILE
from exactdocs.bootstrap.secrets.constants import KEY_FILE
from exactdocs.bootstrap.settings import Settings
from exactdocs.bootstrap.storage.constants import BUSY_TIMEOUT_MS


def create_backup(
    settings: Settings, destination: Path, *, include_secret_key: bool = False
) -> BackupSummary:
    """Write a consistent archive of the instance, while it may be serving.

    Args:
        settings: Where the instance keeps its data.
        destination: The archive to write; it must not exist yet.
        include_secret_key: Also store ``secret.key`` (then guard the archive like the key).

    Returns:
        What was written.

    Raises:
        BackupError: There is no database, or the archive cannot be written there.
    """
    database = database_path(settings)
    if not database.is_file():
        message = (
            f"No ExactDocs database at {database}: set EXACTDOCS_DATA_DIR (or "
            "EXACTDOCS_DATABASE_URL) to the instance's, and run the backup where the server runs."
        )
        raise BackupError(message)
    if destination.exists():
        message = f"{destination} already exists: choose another path, or remove it first."
        raise BackupError(message)
    key = settings.data_dir / KEY_FILE
    if include_secret_key and not key.is_file():
        message = f"There is no {key} to include" + (
            ": the key is EXACTDOCS_SECRET_KEY; keep that variable instead."
            if settings.secret_key
            else "."
        )
        raise BackupError(message)
    try:
        revision, members = _stage_and_write(
            settings, database, destination, include_secret_key=include_secret_key
        )
    except OSError as exc:
        message = f"Cannot write the backup to {destination}: {exc.strerror or exc}."
        raise BackupError(message) from exc
    except sqlite3.Error as exc:  # locked past the busy timeout, or not a database
        message = f"Cannot copy the database {database}: {exc}."
        raise BackupError(message) from exc
    return BackupSummary(
        path=destination,
        schema_revision=revision,
        members=members,
        size=destination.stat().st_size,
    )


def _stage_and_write(
    settings: Settings, database: Path, destination: Path, *, include_secret_key: bool
) -> tuple[str, tuple[str, ...]]:
    """Snapshot and copy every member next to the destination, then write the archive.

    Args:
        settings: Where the instance keeps its data.
        database: The database file.
        destination: The archive to write.
        include_secret_key: Also store ``secret.key``.

    Returns:
        The database's schema revision and the members written (manifest excluded).

    Raises:
        BackupError: The database has no schema revision, or a copy is damaged.
    """
    destination.parent.mkdir(parents=True, exist_ok=True)
    sweep_stale_staging(destination.parent)
    with tempfile.TemporaryDirectory(dir=destination.parent, prefix=STAGING_PREFIX) as tmp:
        staging = Path(tmp)
        members: dict[str, Path] = {}
        # Jobs first: a resumed import may redo a step, never skip one (module docstring).
        jobs = settings.data_dir / JOBS_FILE
        if jobs.is_file():
            members[JOBS_FILE] = _snapshot(jobs, staging / JOBS_FILE)
        members[DATABASE_MEMBER] = _snapshot(database, staging / DATABASE_MEMBER)
        revision = revision_of(members[DATABASE_MEMBER])
        if revision is None:
            message = f"{database} is not an ExactDocs database (it has no schema revision)."
            raise BackupError(message)
        copies = [(KNOWN_HOSTS_FILE, settings.data_dir / KNOWN_HOSTS_FILE)]
        if include_secret_key:
            copies.append((KEY_FILE, settings.data_dir / KEY_FILE))
        for name, source in copies:
            if source.is_file():
                members[name] = shutil.copyfile(source, staging / name)
        manifest = {
            "format": BACKUP_FORMAT,
            "exactdocs_version": __version__,
            "created_at": datetime.now(UTC).isoformat(timespec="seconds"),
            "schema_revision": revision,
            "files": {
                name: {"sha256": _sha256(path), "size": path.stat().st_size}
                for name, path in members.items()
            },
        }
        manifest_path = staging / MANIFEST_MEMBER
        manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        _write_archive(destination, [(MANIFEST_MEMBER, manifest_path), *members.items()])
    return revision, tuple(members)


def _snapshot(source: Path, target: Path) -> Path:
    """Copy a live SQLite database consistently with the online backup API.

    One step: the copy is one read transaction's view, and in WAL mode writers carry on.

    Args:
        source: The database, possibly in use.
        target: Where the copy goes (a self-contained file, rollback journal mode).

    Returns:
        ``target``.

    Raises:
        BackupError: The copy fails its integrity check.
    """
    uri = f"{source.resolve().as_uri()}?mode=rw"  # never create a missing file
    with (
        contextlib.closing(
            sqlite3.connect(uri, uri=True, timeout=BUSY_TIMEOUT_MS / 1000)
        ) as reader,
        contextlib.closing(sqlite3.connect(target)) as writer,
    ):
        reader.execute("PRAGMA query_only=ON")
        reader.backup(writer)
        writer.execute("PRAGMA journal_mode=DELETE")
        check = writer.execute("PRAGMA quick_check").fetchone()[0]
    if check != "ok":
        message = f"The copy of {source} fails SQLite's integrity check: {check}"
        raise BackupError(message)
    return target


def _sha256(path: Path) -> str:
    """Hash a file.

    Args:
        path: The file.

    Returns:
        Its SHA-256, hex.
    """
    digest = hashlib.sha256()
    with path.open("rb") as file:
        while chunk := file.read(COPY_CHUNK_BYTES):
            digest.update(chunk)
    return digest.hexdigest()


def _write_archive(destination: Path, members: list[tuple[str, Path]]) -> None:
    """Write the gzipped tar, private from the first byte, and move it into place at the end.

    Args:
        destination: The archive's final path.
        members: Name in the archive and file, in order.
    """
    partial = destination.with_name(f".{destination.name}.partial")
    descriptor = os.open(partial, os.O_WRONLY | os.O_CREAT | os.O_EXCL, PRIVATE_FILE_MODE)
    try:
        with os.fdopen(descriptor, "wb") as file, tarfile.open(fileobj=file, mode="w:gz") as tar:
            for name, path in members:
                info = tar.gettarinfo(path, arcname=name)
                info.mode, info.uid, info.gid, info.uname, info.gname = (
                    PRIVATE_FILE_MODE,
                    0,
                    0,
                    "",
                    "",
                )
                with path.open("rb") as content:
                    tar.addfile(info, content)
        partial.replace(destination)
    finally:
        partial.unlink(missing_ok=True)


def sweep_stale_staging(folder: Path) -> None:
    """Remove the staging folders of backups that were killed (older than a day).

    A running backup's folder is younger, and is left alone.

    Args:
        folder: Where backups stage (next to an archive, or the data dir for ``-``).
    """
    cutoff = time.time() - STALE_STAGING_SECONDS
    for staging in folder.glob(f"{STAGING_PREFIX}*"):
        with contextlib.suppress(OSError):
            if staging.is_dir() and not staging.is_symlink() and staging.stat().st_mtime < cutoff:
                shutil.rmtree(staging, ignore_errors=True)
