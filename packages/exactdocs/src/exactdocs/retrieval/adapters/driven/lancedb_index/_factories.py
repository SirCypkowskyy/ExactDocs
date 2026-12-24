"""The factories ``INDEX_BACKENDS`` names for the ``lancedb`` backend."""

from collections.abc import Mapping

from exactdocs.retrieval.adapters.driven.lancedb_index._database import (
    LanceDBSettings,
    LanceDBStore,
)
from exactdocs.retrieval.adapters.driven.lancedb_index._options import lancedb_settings
from exactdocs.retrieval.adapters.driven.lancedb_index._search import LanceDBSearchBackend
from exactdocs.retrieval.adapters.driven.lancedb_index._vectors import LanceDBVectorBackend


def _store(settings: LanceDBSettings) -> LanceDBStore:
    """Make the store a backend uses (each backend opens its own connection).

    Args:
        settings: The options.

    Returns:
        A store, not opened.
    """
    return LanceDBStore(settings=settings)


def search_backend(options: Mapping[str, object]) -> LanceDBSearchBackend:
    """Build the search backend from its ``[index_backends.lancedb]`` options.

    Args:
        options: The options (``uri`` at least).

    Returns:
        The backend, not opened.
    """
    return LanceDBSearchBackend(store=_store(lancedb_settings(options)))


def vector_backend(options: Mapping[str, object]) -> LanceDBVectorBackend:
    """Build the vector backend (with native hybrid) from its ``[index_backends.lancedb]``.

    Args:
        options: The options (``uri`` at least).

    Returns:
        The backend, not opened.
    """
    return LanceDBVectorBackend(store=_store(lancedb_settings(options)))
