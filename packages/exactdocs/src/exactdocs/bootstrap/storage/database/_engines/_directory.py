"""The data directory: created private, and proved writable."""

import tempfile
from pathlib import Path

from exactdocs.bootstrap.errors import StartupError


def prepare_directory(path: Path) -> None:
    """Create ``path`` if missing and prove it is writable, or fail naming it.

    Args:
        path: The directory.

    Raises:
        StartupError: The directory cannot be created or written to.
    """
    try:
        path.mkdir(mode=0o700, parents=True, exist_ok=True)  # private when we create it
        with tempfile.TemporaryFile(dir=path):
            pass
    except OSError as exc:
        message = (
            f"Cannot use {path} as data directory: {exc.strerror or exc}. "
            "Make it writable or set EXACTDOCS_DATA_DIR to another directory."
        )
        raise StartupError(message) from exc
