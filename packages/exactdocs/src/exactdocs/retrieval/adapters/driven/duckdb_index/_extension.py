"""Finding the ``fts`` extension its wheel installed."""

import importlib.resources
from pathlib import Path

from exactdocs.retrieval.constants._embedded._duckdb import (
    DUCKDB_FTS_PACKAGE,
)


def fts_extension(version: str) -> Path:
    """Find the ``fts`` extension the ``duckdb-extension-fts`` wheel installed for this DuckDB.

    Args:
        version: DuckDB's version, as ``PRAGMA version`` says it (``v2.0.0``).

    Returns:
        The extension's file.

    Raises:
        FileNotFoundError: The package is missing, or has no file for this DuckDB release.
    """
    try:
        package = importlib.resources.files(DUCKDB_FTS_PACKAGE)
    except ModuleNotFoundError as error:
        message = "the duckdb-extension-fts package is not installed"
        raise FileNotFoundError(message) from error
    found = Path(str(package)) / "extensions" / version / "fts.duckdb_extension"
    if not found.is_file():
        message = f"duckdb-extension-fts has no fts extension for DuckDB {version}"
        raise FileNotFoundError(message)
    return found
