"""The checked options of the backend."""

from dataclasses import dataclass, field

from exactdocs_kernel import OutboundNetwork


@dataclass(frozen=True, slots=True, kw_only=True)
class PineconeOptions:
    """The ``[index_backends.pinecone]`` options, checked."""

    host: str | None
    """The index's host (``https://<index>-<project>.svc.<env>.pinecone.io``); or ``index``."""
    index: str | None
    """The index's name, resolved to its host at start; or ``host``."""
    api_key: str
    """The API key (from the environment or ``api_key_file``; never the TOML file)."""
    namespace: str
    """The namespace this instance keeps its vectors in."""
    hybrid: bool
    """Store sparse vectors and answer hybrid searches (a ``dotproduct`` index)."""
    hybrid_alpha: float
    """The dense half's weight in a hybrid query, 0 to 1."""
    timeout: float
    """Seconds one request may take."""
    network: OutboundNetwork = field(default_factory=OutboundNetwork)
    """The outbound proxy, NO_PROXY and CA bundle (#538)."""
