"""The factories ``INDEX_BACKENDS`` names for the ``libsql`` backend."""

from collections.abc import Mapping

from exactdocs.retrieval.adapters.driven.libsql_index._options import checked_options
from exactdocs.retrieval.adapters.driven.libsql_index._search import LibsqlSearchBackend
from exactdocs.retrieval.adapters.driven.libsql_index._vectors import LibsqlVectorBackend
from exactdocs_kernel import OutboundNetwork


def search_backend(
    options: Mapping[str, object], *, network: OutboundNetwork | None = None
) -> LibsqlSearchBackend:
    """Build the search backend from its ``[index_backends.libsql]`` options.

    ``ValueError`` (or ``TypeError``) for an unknown or invalid option.

    Args:
        options: ``url`` (required), ``auth_token`` / ``auth_token_file``, ``prefix``,
            ``timeout``.
        network: The outbound proxy, NO_PROXY and CA bundle a server is reached with (#538).

    Returns:
        The backend, not connected yet.
    """
    checked = checked_options(options, network)
    return LibsqlSearchBackend(engine=checked.engine, prefix=checked.prefix)


def vector_backend(
    options: Mapping[str, object], *, network: OutboundNetwork | None = None
) -> LibsqlVectorBackend:
    """Build the vector backend from its ``[index_backends.libsql]`` options.

    ``ValueError`` (or ``TypeError``) for an unknown or invalid option.

    Args:
        options: ``url`` (required), ``auth_token`` / ``auth_token_file``, ``prefix``,
            ``timeout``, ``compress_neighbors``, ``max_neighbors``.
        network: The outbound proxy, NO_PROXY and CA bundle a server is reached with (#538).

    Returns:
        The backend, not connected yet.
    """
    checked = checked_options(options, network)
    return LibsqlVectorBackend(
        engine=checked.engine,
        prefix=checked.prefix,
        compress_neighbors=checked.compress_neighbors,
        max_neighbors=checked.max_neighbors,
    )
