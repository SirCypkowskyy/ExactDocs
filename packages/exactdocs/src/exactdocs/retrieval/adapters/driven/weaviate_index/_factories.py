"""The factories ``INDEX_BACKENDS`` names for the ``weaviate`` backend."""

from collections.abc import Mapping

from exactdocs.retrieval.adapters.driven.weaviate_index._config import checked_options
from exactdocs.retrieval.adapters.driven.weaviate_index._search import WeaviateSearchBackend
from exactdocs.retrieval.adapters.driven.weaviate_index._vectors import WeaviateVectorBackend
from exactdocs_kernel import OutboundNetwork


def search_backend(
    options: Mapping[str, object], *, network: OutboundNetwork | None = None
) -> WeaviateSearchBackend:
    """Build the Weaviate search backend from its ``[index_backends.weaviate]`` options.

    Args:
        options: The options (see ``checked_options``).
        network: The outbound proxy, NO_PROXY and CA bundle; none: direct.

    Returns:
        The backend, not connected yet.
    """
    built = checked_options(options, network)
    return WeaviateSearchBackend(
        connect=built.connect, collection=built.collection, deadline=built.deadline
    )


def vector_backend(
    options: Mapping[str, object], *, network: OutboundNetwork | None = None
) -> WeaviateVectorBackend:
    """Build the Weaviate vector backend (with native hybrid) from its options.

    Args:
        options: The options (see ``checked_options``).
        network: The outbound proxy, NO_PROXY and CA bundle; none: direct.

    Returns:
        The backend, not connected yet.
    """
    built = checked_options(options, network)
    return WeaviateVectorBackend(
        connect=built.connect,
        collection=built.collection,
        alpha=built.alpha,
        fusion=built.fusion,
        deadline=built.deadline,
    )
