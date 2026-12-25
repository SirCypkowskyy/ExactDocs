"""The checked options of both backends."""

from dataclasses import dataclass

from exactdocs.retrieval.adapters.driven.redis_index._connection import Connect
from exactdocs.retrieval.kinds import RedisVectorAlgorithm


@dataclass(frozen=True, slots=True, kw_only=True)
class RedisSettings:
    """The options, checked: what both factories build from."""

    connect: Connect
    """Makes a client of the configured server."""
    prefix: str
    """The ``prefix`` option."""
    timeout_ms: int
    """The ``timeout`` option, in milliseconds."""
    hybrid: bool
    """The ``hybrid`` option."""
    algorithm: RedisVectorAlgorithm
    """The ``vector_algorithm`` option."""
