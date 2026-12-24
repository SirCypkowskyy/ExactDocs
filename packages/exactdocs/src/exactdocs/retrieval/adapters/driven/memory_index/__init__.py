"""The reference external index backend: dictionaries in this process (``memory``).

What an external backend adapter looks like (#352): it implements ``SearchBackend`` and
``VectorBackend`` (and, optionally, ``NativeHybrid``) over its own client, and holds derived
data only. This one keeps nothing across a restart, so every start finds it empty and
``exactdocs index check`` reports every version missing until ``exactdocs index rebuild``: it is
for tests and for trying the extension point, never for production.
"""

from exactdocs.retrieval.adapters.driven.memory_index._factories import (
    search_backend,
    vector_backend,
)
from exactdocs.retrieval.adapters.driven.memory_index._search import InMemorySearchBackend
from exactdocs.retrieval.adapters.driven.memory_index._vectors import InMemoryVectorBackend

__all__ = [
    "InMemorySearchBackend",
    "InMemoryVectorBackend",
    "search_backend",
    "vector_backend",
]
