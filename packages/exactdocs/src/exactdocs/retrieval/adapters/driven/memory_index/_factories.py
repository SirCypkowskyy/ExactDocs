"""The factories ``INDEX_BACKENDS`` names for the ``memory`` backend."""

from collections.abc import Mapping

from exactdocs.retrieval.adapters.driven.memory_index._search import InMemorySearchBackend
from exactdocs.retrieval.adapters.driven.memory_index._vectors import InMemoryVectorBackend


def search_backend(options: Mapping[str, object]) -> InMemorySearchBackend:
    """Build the search backend from its ``[index_backends.memory]`` options (it takes none).

    Args:
        options: The options; must be empty.

    Returns:
        A new, empty backend.

    Raises:
        ValueError: An option was given.
    """
    if options:
        message = f"the memory backend takes no options (got {', '.join(sorted(options))})"
        raise ValueError(message)
    return InMemorySearchBackend()


def vector_backend(options: Mapping[str, object]) -> InMemoryVectorBackend:
    """Build the vector backend from its ``[index_backends.memory]`` options (it takes none).

    Args:
        options: The options; must be empty.

    Returns:
        A new, empty backend.

    Raises:
        ValueError: An option was given.
    """
    if options:
        message = f"the memory backend takes no options (got {', '.join(sorted(options))})"
        raise ValueError(message)
    return InMemoryVectorBackend()
