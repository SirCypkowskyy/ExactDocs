"""Reading one checked-out file as an import takes it: a plain file within its limit, as text."""

import os
import stat
from collections.abc import Generator, Mapping, Sequence
from contextlib import contextmanager, suppress
from dataclasses import replace
from pathlib import Path
from typing import BinaryIO

from exactdocs.ingestion.constants import MAX_CONTROL_RATIO
from exactdocs.ingestion.constants._use_cases import _BOMS, _NOT_TEXT
from exactdocs.ingestion.models import FetchedFile, ImportedInstruction, ProblemCode, git_blob_sha
from exactdocs.ingestion.use_cases._imports._instructions import Instructions
from exactdocs.ingestion.use_cases._imports._skips import Skip


def instructions_of(paths: Sequence[str], found: Mapping[str, FetchedFile]) -> Instructions:
    """Decode the instruction files read; a missing one is not a problem.

    One that could not be read (too big, not a regular file, a link that leads nowhere usable)
    or is not text is turned away. The text is decoded as an article's is and kept verbatim: it
    is untrusted, and retrieval frames it as such.

    Args:
        paths: The repository paths looked for, in order.
        found: What the reader returned for them.

    Returns:
        What was kept and what was turned away.
    """
    files: list[ImportedInstruction] = []
    skipped: list[Skip] = []
    for path in paths:
        read = found.get(path)
        if read is None or (read.data is None and read.problem is None):
            continue
        if read.data is None:
            code = read.code or ProblemCode.UNREADABLE
            skipped.append(Skip(code=code, reason=read.problem or "unreadable", path=path))
            continue
        text = decode_text(read.data)
        if isinstance(text, Skip):
            skipped.append(replace(text, path=path))
        else:
            files.append(ImportedInstruction(path=path, content=text))
    return Instructions(files=tuple(files), skipped=tuple(skipped))


def through_a_link(folder: Path, path: str) -> bool:
    """Whether any directory on the way to ``path`` is a symlink (it could lead out of ``folder``).

    ``read_plain`` only refuses a link as the last component. Git is run with
    ``core.symlinks=false``, so a real checkout holds none; this keeps a checkout that does from
    reading the host's files.

    Args:
        folder: The checkout's folder.
        path: A repository path.

    Returns:
        True when a folder on the way is a symlink.
    """
    current = folder
    for part in path.split("/")[:-1]:
        current /= part
        try:
            if stat.S_ISLNK(current.lstat().st_mode):
                return True
        except OSError:
            return False  # absent: the read reports it
    return False


def load_file(folder: Path, path: str, limit: int) -> tuple[str, str, int] | Skip:
    """Read and decode one file, or say why it is skipped.

    Returns the blob SHA, the text and the byte size. A file over ``limit`` bytes is not read
    at all. Anything that is not a plain file (a symlink could point outside the checkout) or not
    readable is skipped, as is text that no supported encoding decodes.
    The blob SHA is hashed from the checked-out bytes, which equals git's because the
    ``GitGateway`` must check files out verbatim (no eol or filter conversion).
    Chunk sets are reused by blob SHA, so changing ``decode_text`` leaves already-imported blobs
    with their old text until they change; a UTF-8 BOM is stripped now (``utf-8-sig``), so
    blobs imported before that may still carry U+FEFF in their chunks.

    Args:
        folder: The checkout's folder.
        path: The file's repository path.
        limit: The most bytes it may have.

    Returns:
        The blob SHA, the text and the byte size, or why it is skipped.
    """
    try:
        path.encode()
    except UnicodeEncodeError:
        return Skip(code=ProblemCode.BAD_FILE_NAME, reason="file name is not valid UTF-8")
    try:
        data = read_plain(folder / path, limit)
    except OSError:
        return Skip(code=ProblemCode.UNREADABLE, reason="unreadable")
    if isinstance(data, Skip):
        return data
    text = decode_text(data)
    if isinstance(text, Skip):
        return text
    return git_blob_sha(data), text, len(data)


def decode_text(data: bytes) -> str | Skip:
    """UTF-8, else UTF-16/32 announced by a BOM, else Windows-1252; NUL bytes mean binary.

    Windows-1252 stands in for Latin-1 (it is a superset where text lives); bytes it leaves
    undefined, or more than 2% control characters, make the file undecodable. Not detected:
    UTF-16/32 without a BOM (reported as binary, or imported as mojibake when it has no NULs),
    and other legacy charsets (CJK, Cyrillic) that happen to pass as Windows-1252. A real
    charset detector is not worth a dependency.

    Args:
        data: The file's bytes.

    Returns:
        The text, or why it is skipped.
    """
    for bom, codec in _BOMS:
        if data.startswith(bom):
            try:
                return data.decode(codec)
            except UnicodeDecodeError:
                return Skip(code=ProblemCode.UNDECODABLE, reason=_NOT_TEXT)
    if b"\0" in data:
        return Skip(code=ProblemCode.BINARY, reason="binary file")
    with suppress(UnicodeDecodeError):
        return data.decode("utf-8-sig")
    with suppress(UnicodeDecodeError):
        text = data.decode("cp1252")
        controls = sum(c < " " and c not in "\t\n\r\f" for c in text)
        if controls <= len(text) * MAX_CONTROL_RATIO:
            return text
    return Skip(code=ProblemCode.UNDECODABLE, reason=_NOT_TEXT)


def read_plain(file: Path, limit: int) -> bytes | Skip:
    """Return the bytes of a plain file of up to ``limit`` bytes, else why it is skipped.

    Args:
        file: The file.
        limit: The most bytes it may have.

    Returns:
        Its bytes, or why it is skipped.
    """
    too_big = Skip(code=ProblemCode.TOO_LARGE, reason=f"larger than {limit} bytes")
    not_a_file = Skip(code=ProblemCode.NOT_A_FILE, reason="not a regular file")
    info = file.lstat()
    if not stat.S_ISREG(info.st_mode):
        return not_a_file
    if info.st_size > limit:
        return too_big
    with _open_plain(file) as handle:
        if not stat.S_ISREG(os.fstat(handle.fileno()).st_mode):  # swapped since lstat
            return not_a_file
        data = handle.read(limit + 1)
    return data if len(data) <= limit else too_big


@contextmanager
def _open_plain(file: Path) -> Generator[BinaryIO]:
    """Open for reading without following a symlink; the descriptor is always closed.

    Args:
        file: The file.

    Yields:
        The binary file object.
    """
    fd = os.open(file, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    try:
        handle = os.fdopen(fd, "rb")
    except BaseException:
        os.close(fd)
        raise
    with handle:
        yield handle
