"""The options, once checked."""

from dataclasses import dataclass

from weaviate.classes.query import HybridFusion

from exactdocs.retrieval.adapters.driven.weaviate_index._collections import Connect


@dataclass(frozen=True, slots=True, kw_only=True)
class WeaviateOptions:
    """The validated ``[index_backends.weaviate]`` options both backends are built from."""

    connect: Connect
    """Makes a client of the configured server."""
    collection: str
    """The collections' prefix."""
    alpha: float
    """Native hybrid's weight of the vector."""
    fusion: HybridFusion
    """Native hybrid's fusion algorithm."""
    deadline: float
    """Seconds one call may take (the ``timeout`` option)."""
