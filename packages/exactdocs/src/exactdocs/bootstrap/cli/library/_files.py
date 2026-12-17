"""Read size-limited inputs and validate secret files."""

import os
import stat

from exactdocs.bootstrap.cli.client import printable
from exactdocs.bootstrap.cli.constants import MAX_SECRET_BYTES
from exactdocs.bootstrap.cli.library._errors.usage import UsageError
from exactdocs.bootstrap.cli.library._output import to_stderr


def read_capped(path: str, cap: int = MAX_SECRET_BYTES, *, secret: bool = True) -> bytes:
    """Return the file's bytes (one more than the cap if it is longer); refuse non-regular files.

    Args:
        path: The file.
        cap: The most bytes it may have.
        secret: Warn when others can read it.

    Returns:
        At most ``cap + 1`` bytes.

    Raises:
        UsageError: It is not a regular file.
    """
    descriptor = os.open(path, os.O_RDONLY | os.O_NONBLOCK)  # a FIFO must not block us
    with os.fdopen(descriptor, "rb") as handle:
        info = os.fstat(handle.fileno())
        if not stat.S_ISREG(info.st_mode):
            message = f"{printable(path)} is not a regular file"
            raise UsageError(message)
        if secret and os.name == "posix" and info.st_mode & 0o077:
            to_stderr(f"warning: {printable(path)} is readable by others; run chmod 600")
        return handle.read(cap + 1)


def read_secret(path: str) -> str:
    """Read a token or key file; refuse what cannot be one, warn when others can read it.

    The content never appears in a message. A file over the cap is refused, not cut off.

    Args:
        path: The file.

    Returns:
        Its text.

    Raises:
        UsageError: It cannot be read, is not UTF-8, is over ``MAX_SECRET_BYTES`` or is blank.
    """
    try:
        data = read_capped(path)
        text = data.decode("utf-8")
    except (OSError, UnicodeError) as exc:
        message = f"cannot read {printable(path)} ({exc.__class__.__name__})"
        raise UsageError(message) from None
    if len(data) > MAX_SECRET_BYTES:
        message = f"{printable(path)} is over {MAX_SECRET_BYTES // 1024} KB: not a token or key"
        raise UsageError(message)
    if not text.strip():
        message = f"{printable(path)} is empty"
        raise UsageError(message)
    return text
