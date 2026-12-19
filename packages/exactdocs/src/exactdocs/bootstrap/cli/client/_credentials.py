"""Save and remove credentials in the client config file."""

import json
import os
import tempfile
from pathlib import Path

from exactdocs.bootstrap.cli.client._config import ClientConfig
from exactdocs.bootstrap.cli.client._error import ClientError


def store(path: Path, config: ClientConfig) -> None:
    """Write the credentials atomically; the file is created readable by its owner only.

    Args:
        path: The config file.
        config: The server and token to store.

    Raises:
        ClientError: The file cannot be written.
    """
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    descriptor, name = tempfile.mkstemp(dir=path.parent, prefix=".config.", suffix=".tmp")
    temporary = Path(name)  # mkstemp creates it 0600 and uniquely
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            json.dump({"url": config.url, "token": config.token}, handle)
            handle.flush()
            os.fsync(handle.fileno())
        temporary.replace(path)
    except OSError as exc:
        message = f"cannot write {path} ({exc.__class__.__name__})"
        raise ClientError(message) from None
    finally:
        temporary.unlink(missing_ok=True)


def forget(path: Path) -> bool:
    """Delete the stored credentials; whether there were any.

    Args:
        path: The config file.

    Returns:
        ``True`` when a file was deleted.
    """
    try:
        path.unlink()
    except FileNotFoundError:
        return False
    return True
