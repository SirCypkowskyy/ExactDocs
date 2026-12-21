"""Build either backend (no connection is made until ``open``)."""

from collections.abc import Callable

from exactdocs.retrieval.adapters.driven.elastic_index._cluster import Cluster
from exactdocs.retrieval.adapters.driven.elastic_index._engine import Engine
from exactdocs.retrieval.adapters.driven.elastic_index._options import ElasticOptions
from exactdocs.retrieval.adapters.driven.elastic_index._search import ElasticSearchBackend
from exactdocs.retrieval.adapters.driven.elastic_index._vectors import ElasticVectorBackend
from exactdocs.retrieval.constants._search_servers import ElasticFlavour


def make_search_backend(
    name: ElasticFlavour,
    flavour: ElasticFlavour,
    options: ElasticOptions,
    connect: Callable[[ElasticOptions], Engine],
) -> ElasticSearchBackend:
    """Build a search backend (no connection is made until ``open``).

    Args:
        name: The registered name.
        flavour: The engine.
        options: The checked options.
        connect: Builds the engine's client.

    Returns:
        The backend.
    """
    cluster = Cluster(name=name, flavour=flavour, options=options, connect=connect)
    return ElasticSearchBackend(cluster=cluster)


def make_vector_backend(
    name: ElasticFlavour,
    flavour: ElasticFlavour,
    options: ElasticOptions,
    connect: Callable[[ElasticOptions], Engine],
) -> ElasticVectorBackend:
    """Build a vector backend (no connection is made until ``open``).

    Args:
        name: The registered name.
        flavour: The engine.
        options: The checked options.
        connect: Builds the engine's client.

    Returns:
        The backend.
    """
    cluster = Cluster(name=name, flavour=flavour, options=options, connect=connect)
    return ElasticVectorBackend(cluster=cluster)
