"""A backend's checked options table."""

from dataclasses import dataclass, field

from exactdocs.retrieval.constants._search_servers import (
    ELASTIC_INDEX_PREFIX,
    ELASTIC_NUM_CANDIDATES,
    ELASTIC_REQUEST_TIMEOUT,
)
from exactdocs_kernel import OutboundNetwork


@dataclass(frozen=True, slots=True, kw_only=True)
class ElasticOptions:
    """An ``[index_backends.elasticsearch]`` or ``[index_backends.opensearch]`` table, checked."""

    urls: tuple[str, ...]
    """The cluster's nodes (``url``: one URL, or several separated by commas)."""
    index_prefix: str = ELASTIC_INDEX_PREFIX
    """What every index name starts with."""
    api_key: str | None = None
    """An Elasticsearch API key (``api_key`` from the environment, or ``api_key_file``)."""
    username: str | None = None
    """The basic-auth user."""
    password: str | None = None
    """The basic-auth password (``password`` from the environment, or ``password_file``)."""
    token: str | None = None
    """A bearer token (``token`` from the environment, or ``token_file``)."""
    ca_certs: str | None = None
    """A PEM file of the certificate authorities a ``https`` cluster's certificate is checked
    against (the system's when unset)."""
    verify_certs: bool = True
    """Whether the certificate is checked at all."""
    request_timeout: float = ELASTIC_REQUEST_TIMEOUT
    """Seconds before a request gives up."""
    number_of_shards: int = 1
    """Primary shards of each index ExactDocs creates."""
    number_of_replicas: int | None = None
    """Replicas of each index ExactDocs creates (the cluster's default when unset)."""
    num_candidates: int = ELASTIC_NUM_CANDIDATES
    """The fewest HNSW candidates a kNN search considers."""
    refresh: str = "wait_for"
    """How a write waits until it is searchable (``ELASTIC_REFRESH``)."""
    network: OutboundNetwork = field(default_factory=OutboundNetwork, repr=False)
    """The outbound proxy, NO_PROXY and CA bundle (#538); the bundle is the default
    ``ca_certs``."""
