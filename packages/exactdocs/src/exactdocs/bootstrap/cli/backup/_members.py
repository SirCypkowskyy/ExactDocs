"""Stage and verify archive members before installing them together."""

import hashlib
import os
import tarfile
from pathlib import Path
from typing import IO, Any

from exactdocs.bootstrap.cli.backup._database import revision_of
from exactdocs.bootstrap.cli.backup._error import BackupError
from exactdocs.bootstrap.cli.constants import (
    COPY_CHUNK_BYTES,
    DATABASE_MEMBER,
    PRIVATE_FILE_MODE,
)

type Declared = dict[str, Any]
"""A manifest's entry for one member: ``{"sha256": str, "size": int}``, checked by ``_declared``."""


def extract(
    tar: tarfile.TarFile, archive: Path, files: dict[str, Declared], targets: dict[str, Path]
) -> None:
    """Write every member next to its target, check it, then move them all into place.

    Args:
        tar: The open archive.
        archive: Its path, for messages.
        files: Member name to its declared SHA-256 and size.
        targets: Member name to the path it is restored to.

    Raises:
        BackupError: A member is missing, not a file, larger than declared or differs from its
            checksum; the database is not an ExactDocs one; or a file cannot be written.
    """
    staged: dict[str, Path] = {}
    try:
        _stage(tar, archive, files, targets, staged)
        for name, path in staged.items():
            path.replace(targets[name])
        staged.clear()
    except OSError as exc:  # disk full, permissions, a read-only volume
        where = targets[DATABASE_MEMBER].parent
        message = f"Cannot restore into {where}: {exc.strerror or exc}. Nothing was kept."
        raise BackupError(message) from exc
    finally:
        for path in staged.values():
            path.unlink(missing_ok=True)


def _stage(
    tar: tarfile.TarFile,
    archive: Path,
    files: dict[str, Declared],
    targets: dict[str, Path],
    staged: dict[str, Path],
) -> None:
    """Write each member to a staging file next to its target and check it.

    Args:
        tar: The open archive.
        archive: Its path, for messages.
        files: Member name to its declared SHA-256 and size.
        targets: Member name to the path it is restored to.
        staged: Filled with member name to staging file, as each is started (for cleanup).

    Raises:
        BackupError: A member is larger than declared or differs from its checksum, or the
            database is not an ExactDocs one.
    """
    for name, declared in files.items():
        target = targets[name]
        target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        staged[name] = target.with_name(f".{target.name}.restoring")
        if _copy_member(tar, name, staged[name], declared) != declared["sha256"]:
            message = f"{archive} is damaged ({name} differs from its checksum)."
            raise BackupError(message)
    if revision_of(staged[DATABASE_MEMBER]) is None:
        message = f"{archive} holds no ExactDocs database."
        raise BackupError(message)


def _copy_member(tar: tarfile.TarFile, name: str, target: Path, declared: Declared) -> str:
    """Copy one regular-file member out of the archive (never a link or a path of its own).

    Args:
        tar: The open archive.
        name: The member.
        target: The staging file to write, private; a leftover of a killed restore is replaced.
        declared: The member's SHA-256 and size from the manifest.

    Returns:
        The SHA-256 of what was written.

    Raises:
        BackupError: The member is missing, not a regular file, or larger than declared.
    """
    try:
        member = tar.getmember(name)
    except KeyError:
        member = None
    source: IO[bytes] | None = tar.extractfile(member) if member and member.isreg() else None
    if source is None:
        message = f"The backup lacks {name}, or it is not a regular file."
        raise BackupError(message)
    digest = hashlib.sha256()
    written = 0
    target.unlink(missing_ok=True)  # ours by name: left by a restore that was killed
    descriptor = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, PRIVATE_FILE_MODE)
    with os.fdopen(descriptor, "wb") as file, source:
        while chunk := source.read(COPY_CHUNK_BYTES):
            written += len(chunk)
            if written > declared["size"]:
                message = f"The backup's {name} is larger than its manifest says: it is damaged."
                raise BackupError(message)
            digest.update(chunk)
            file.write(chunk)
    return digest.hexdigest()
