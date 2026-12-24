"""The factory ``INDEX_BACKENDS`` names for the ``milvus`` backend."""

from collections.abc import Mapping

from exactdocs.retrieval.adapters.driven.milvus_index._hybrid import MilvusHybridVectorBackend
from exactdocs.retrieval.adapters.driven.milvus_index._options import backend_options, flag
from exactdocs.retrieval.adapters.driven.milvus_index._vectors import MilvusVectorBackend
from exactdocs_kernel import OutboundNetwork


def vector_backend(
    options: Mapping[str, object], *, network: OutboundNetwork | None = None
) -> MilvusVectorBackend:
    """Build the vector backend from its ``[index_backends.milvus]`` options (no connection yet).

    Options: ``uri`` (required: ``http://host:19530``, ``https://...`` for Zilliz Cloud, or a
    Milvus Lite ``/path/name.db``), ``collection`` (the collections' prefix, ``exactdocs``),
    ``token`` or ``token_file`` (a server's ``user:password`` or API key; ``token`` from the
    environment only), ``db_name``, ``timeout`` (seconds, 30), ``hybrid`` (native BM25 and
    dense hybrid, ``true``) and ``consistency_level`` (``Strong``).

    Args:
        options: The options.
        network: The outbound proxy, NO_PROXY and CA bundle a server is reached with (#538);
            none: direct, the system's trust.

    Returns:
        The backend: with ``NativeHybrid`` unless ``hybrid = false``.
    """
    fields = backend_options(options)
    reach = network or OutboundNetwork()
    if flag(options, "hybrid", default=True):
        return MilvusHybridVectorBackend(**fields, network=reach)
    return MilvusVectorBackend(**fields, network=reach)
