"""Validate an archive and its destination before restoring and migrating."""

import asyncio
import contextlib
import json
import os
import shutil
import tarfile
import zlib
from collections.abc import Generator
from pathlib import Path
from typing import Any

from alembic.script import ScriptDirectory

from exactdocs import __version__
from exactdocs.bootstrap.cli.backup._database import database_path
from exactdocs.bootstrap.cli.backup._error import BackupError
from exactdocs.bootstrap.cli.backup._members import Declared, extract
from exactdocs.bootstrap.cli.backup._restore_summary import RestoreSummary
from exactdocs.bootstrap.cli.constants import (
    BACKUP_FORMAT,
    DATABASE_MEMBER,
    MANIFEST_MEMBER,
    MAX_MANIFEST_BYTES,
    RESTORE_FREE_MARGIN_BYTES,
)
from exactdocs.bootstrap.constants import JOBS_FILE, KNOWN_HOSTS_FILE
from exactdocs.bootstrap.container import ReadOnlyContainer
from exactdocs.bootstrap.secrets.constants import KEY_FILE
from exactdocs.bootstrap.settings import Settings
from exactdocs.bootstrap.storage.database import migrate, open_database, schema_head
from exactdocs.bootstrap.storage.revisions import alembic_config


async def restore_backup(settings: Settings, archive: Path) -> RestoreSummary:
    """Restore an archive into a data directory that holds no instance, then migrate it.

    Nothing is written before the archive is known to be complete, intact, not newer than this
    build, and small enough for the disk. A ``BackupError`` says why it is refused.

    Args:
        settings: Where the restored instance will keep its data.
        archive: An archive ``create_backup`` wrote.

    Returns:
        What was restored.
    """
    database = database_path(settings)
    targets = {
        DATABASE_MEMBER: database,
        JOBS_FILE: settings.data_dir / JOBS_FILE,
        KNOWN_HOSTS_FILE: settings.data_dir / KNOWN_HOSTS_FILE,
        KEY_FILE: settings.data_dir / KEY_FILE,
    }
    manifest, files = await asyncio.to_thread(_unpack, archive, targets)
    engine = open_database(settings)
    try:
        await migrate(engine)
    finally:
        await engine.dispose()
    read = ReadOnlyContainer.build(settings)
    async with read.running():
        index = await read.retrieval.get_search_index_state()
    return RestoreSummary(
        members=tuple(files),
        version=str(manifest.get("exactdocs_version", "unknown")),
        schema_from=str(manifest["schema_revision"]),
        schema_to=schema_head(),
        reindex_required=index.needs_rebuild,
    )


def _unpack(archive: Path, targets: dict[str, Path]) -> tuple[dict[str, Any], dict[str, Declared]]:
    """Check the archive and the data directory, then put the archive's files in place.

    Args:
        archive: The archive.
        targets: Member name to the path it is restored to.

    Returns:
        The manifest and its files.

    Raises:
        BackupError: The archive is unusable or newer, the data directory holds an instance,
            or the files do not fit.
    """
    database = targets[DATABASE_MEMBER]
    with _open_archive(archive) as tar:
        manifest = _manifest(tar, archive, allowed=set(targets))
        revision = str(manifest["schema_revision"])
        _refuse_newer(revision)
        files: dict[str, Declared] = manifest["files"]
        # Whatever the archive holds: any of these means another instance lives here.
        always = (
            database,
            _sidecar(database, "-wal"),
            _sidecar(database, "-shm"),
            targets[JOBS_FILE],
        )
        occupied = [
            path
            for path in (*always, *(targets[name] for name in files))
            if os.path.lexists(path)  # a dangling link counts too
        ]
        if occupied:
            message = (
                f"{occupied[0]} already exists: the data directory already holds an instance. "
                "Restore only into an empty data directory (EXACTDOCS_DATA_DIR), with the server "
                "stopped."
            )
            raise BackupError(message)
        _check_room(tar, archive, files, targets)
        extract(tar, archive, files, targets)
    return manifest, files


def _refuse_newer(revision: str) -> None:
    """Refuse a schema revision this build does not know: a newer release wrote it.

    Args:
        revision: The backup's schema revision.

    Raises:
        BackupError: The revision is unknown.
    """
    script = ScriptDirectory.from_config(alembic_config())
    if revision in {r.revision for r in script.walk_revisions()}:
        return
    message = (
        f"The backup's database is at schema revision {revision}, newer than this ExactDocs "
        f"{__version__} knows (up to {script.get_current_head()}). Restore it with the release "
        "that made it, or a newer one (for uvx: `uvx --refresh exactdocs`)."
    )
    raise BackupError(message)


@contextlib.contextmanager
def _open_archive(archive: Path) -> Generator[tarfile.TarFile]:
    """Open a backup archive for reading.

    Args:
        archive: The file.

    Yields:
        The open tar.

    Raises:
        BackupError: It is missing, not a gzipped tar, or cut short.
    """
    if not archive.is_file():
        message = f"There is no backup at {archive}."
        raise BackupError(message)
    try:
        with tarfile.open(archive, mode="r:gz") as tar:
            yield tar
    except (tarfile.TarError, EOFError, zlib.error) as exc:
        message = f"{archive} is not a readable ExactDocs backup (a gzipped tar): {exc}."
        raise BackupError(message) from exc


def _manifest(tar: tarfile.TarFile, archive: Path, *, allowed: set[str]) -> dict:
    """Read and check the archive's manifest.

    Args:
        tar: The open archive.
        archive: Its path, for messages.
        allowed: The member names a restore knows how to place.

    Returns:
        The manifest.

    Raises:
        BackupError: It is missing, of another format, or lists unknown or missing files.
    """
    try:
        member = tar.getmember(MANIFEST_MEMBER)
        readable = member.isreg() and member.size <= MAX_MANIFEST_BYTES
        file = tar.extractfile(member) if readable else None
        manifest = json.load(file) if file else None
    except KeyError, ValueError, tarfile.TarError, OSError, EOFError:
        manifest = None
    if not isinstance(manifest, dict):
        message = f"{archive} is not an ExactDocs backup (no readable {MANIFEST_MEMBER})."
        raise BackupError(message)
    if manifest.get("format") != BACKUP_FORMAT:
        message = (
            f"{archive} is a backup of format {manifest.get('format')!r}; this ExactDocs "
            f"{__version__} reads format {BACKUP_FORMAT}. Restore it with the release that made "
            f"it ({manifest.get('exactdocs_version', 'unknown')}) or a newer one."
        )
        raise BackupError(message)
    files = manifest.get("files")
    if (
        not isinstance(files, dict)
        or DATABASE_MEMBER not in files
        or not set(files) <= allowed
        or not all(_declared(entry) for entry in files.values())
        or not isinstance(manifest.get("schema_revision"), str)
    ):
        message = f"{archive} has a damaged manifest: restore from another backup."
        raise BackupError(message)
    return manifest


def _sidecar(database: Path, suffix: str) -> Path:
    """Name a SQLite companion file of the database (``-wal``, ``-shm``).

    Args:
        database: The database file.
        suffix: The companion's suffix.

    Returns:
        Its path.
    """
    return database.with_name(database.name + suffix)


def _check_room(
    tar: tarfile.TarFile, archive: Path, files: dict[str, Declared], targets: dict[str, Path]
) -> None:
    """Refuse before writing when a member's size disagrees, or the disk lacks room for them.

    Args:
        tar: The open archive.
        archive: Its path, for messages.
        files: Member name to its declared SHA-256 and size.
        targets: Member name to the path it is restored to.

    Raises:
        BackupError: A member's size differs from the manifest, or a filesystem lacks room.
    """
    needed: dict[Path, int] = {}
    for name, declared in files.items():
        try:
            size: int = tar.getmember(name).size
        except KeyError:
            size = -1
        if size != declared["size"]:
            message = f"{archive} is damaged ({name} is not the size its manifest says)."
            raise BackupError(message)
        where = _existing_ancestor(targets[name].parent)
        needed[where] = needed.get(where, 0) + size
    for where, size in needed.items():
        free = shutil.disk_usage(where).free
        if size + RESTORE_FREE_MARGIN_BYTES > free:
            message = (
                f"Not enough room under {where}: the restore needs {size} bytes plus "
                f"{RESTORE_FREE_MARGIN_BYTES} to spare, and {free} are free."
            )
            raise BackupError(message)


def _existing_ancestor(path: Path) -> Path:
    """Return the closest existing folder at or above ``path`` (the one a restore will create into).

    Args:
        path: A folder that may not exist yet.

    Returns:
        The folder whose filesystem the files will land on.
    """
    while not path.exists() and path.parent != path:
        path = path.parent
    return path


def _declared(entry: object) -> bool:
    """Tell whether a manifest entry declares a SHA-256 and a size.

    Args:
        entry: The value under a member name in ``files``.

    Returns:
        Whether it has the expected shape.
    """
    return (
        isinstance(entry, dict)
        and isinstance(entry.get("sha256"), str)
        and isinstance(entry.get("size"), int)
        and not isinstance(entry.get("size"), bool)
        and entry["size"] >= 0
    )
