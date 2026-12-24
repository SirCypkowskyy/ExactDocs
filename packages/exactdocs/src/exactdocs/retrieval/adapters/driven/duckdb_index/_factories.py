"""The options, and the factories ``INDEX_BACKENDS`` names for the ``duckdb`` backend."""

from collections.abc import Mapping
from pathlib import Path

from exactdocs.retrieval.adapters.driven.duckdb_index._database import Config, DuckDBFile
from exactdocs.retrieval.adapters.driven.duckdb_index._search import DuckDBSearchBackend
from exactdocs.retrieval.adapters.driven.duckdb_index._vectors import DuckDBVectorBackend
from exactdocs.retrieval.constants._embedded._duckdb import (
    DUCKDB_BACKEND,
    DUCKDB_CONFIG,
    DUCKDB_OPTIONS,
)


def _file(options: Mapping[str, object]) -> DuckDBFile:
    """Check the ``[index_backends.duckdb]`` options and describe the file they name.

    Args:
        options: ``path`` (required), ``threads``, ``memory_limit``.

    Returns:
        The file, not opened yet.

    Raises:
        ValueError: An option is unknown, ``path`` is missing or names no file, or ``threads`` is
            not a positive number.
    """
    unknown = sorted(set(options) - DUCKDB_OPTIONS)
    if unknown:
        known = ", ".join(sorted(DUCKDB_OPTIONS))
        message = f"the duckdb backend takes {known} (got {', '.join(unknown)})"
        raise ValueError(message)
    raw = str(options.get("path") or "").strip()
    if not raw or raw.startswith(":memory:"):
        message = "the duckdb backend needs `path`, the database file (e.g. /data/index.duckdb)"
        raise ValueError(message)
    config: Config = dict(DUCKDB_CONFIG)
    if (threads := options.get("threads")) is not None:
        count = int(str(threads))
        if count < 1:
            message = f"the duckdb backend's `threads` must be at least 1 (got {count})"
            raise ValueError(message)
        config["threads"] = count
    if (memory := options.get("memory_limit")) is not None:
        config["memory_limit"] = str(memory)
    return DuckDBFile(name=DUCKDB_BACKEND, path=Path(raw).expanduser(), config=config)


def search_backend(options: Mapping[str, object]) -> DuckDBSearchBackend:
    """Build the search backend from its ``[index_backends.duckdb]`` options.

    Args:
        options: ``path`` (required), ``threads``, ``memory_limit``.

    Returns:
        The backend, not opened yet.
    """
    return DuckDBSearchBackend(file=_file(options))


def vector_backend(options: Mapping[str, object]) -> DuckDBVectorBackend:
    """Build the vector backend from its ``[index_backends.duckdb]`` options.

    Args:
        options: ``path`` (required), ``threads``, ``memory_limit``.

    Returns:
        The backend, not opened yet.
    """
    return DuckDBVectorBackend(file=_file(options))
