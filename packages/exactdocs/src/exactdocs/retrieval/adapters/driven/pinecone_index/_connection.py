"""The clients of the backend, and the index they reach."""

from dataclasses import dataclass, field

from pinecone import AsyncIndex, AsyncPinecone

from exactdocs.retrieval.adapters.driven.pinecone_index._errors import answering
from exactdocs.retrieval.adapters.driven.pinecone_index._options import PineconeOptions
from exactdocs.retrieval.constants._vector_databases import (
    PINECONE_API_URL,
    PINECONE_BACKEND,
    PINECONE_HYBRID_METRIC,
    PINECONE_METRICS,
)
from exactdocs.retrieval.errors import IndexBackendUnavailableError
from exactdocs.retrieval.models import (
    EmbeddingSpace,
)


@dataclass(slots=True, kw_only=True)  # conventions: allow-mutable-dataclass -- opened at start
class PineconeConnection:
    """The open clients of ``PineconeVectorBackend``, and what it knows of its index."""

    options: PineconeOptions
    """The checked options."""
    name: str = PINECONE_BACKEND
    """The registered name."""
    _client: AsyncPinecone | None = field(default=None, init=False)
    """The control-plane client, from ``open``."""
    _index: AsyncIndex | None = field(default=None, init=False)
    """The index's data-plane client, from ``open``."""
    _dimension: int = field(default=0, init=False)
    """The index's dimension, read at ``open``."""

    async def open(self) -> None:
        """Connect to the index and check it can hold ExactDocs' vectors.

        Raises:
            IndexBackendUnavailableError: Pinecone does not answer, refuses the key, or the
                index is not a dense ``cosine`` / ``dotproduct`` one (``dotproduct`` with
                ``hybrid``).
        """
        try:
            self._dimension = await self._connect()
        except IndexBackendUnavailableError:
            await self.close()  # what was opened before the failure
            raise

    async def _connect(self) -> int:
        """Open the clients and read the index's dimension and metric.

        Returns:
            The index's dimension.

        Raises:
            IndexBackendUnavailableError: The index has no dense vectors or another metric.
        """
        options = self.options
        with answering(self.name):
            network = options.network
            # One proxy for the client: the index's host decides (the API's when only the
            # index's name is given and its host is looked up there).
            where = options.host or PINECONE_API_URL
            self._client = AsyncPinecone(
                api_key=options.api_key,
                timeout=options.timeout,
                proxy_url=network.proxy_for(where),
                ssl_ca_certs=network.ca_bundle,
            )
            self._index = (
                await self._client.index(host=options.host)
                if options.host
                else await self._client.index(name=options.index or "")
            )
            stats = await self._index.describe_index_stats()
        if not stats.dimension:
            raise IndexBackendUnavailableError(self.name, "the index holds no dense vectors")
        metric = (stats.metric or "").lower()
        wanted = {PINECONE_HYBRID_METRIC} if options.hybrid else PINECONE_METRICS
        if metric and metric not in wanted:
            reason = f"the index's metric is {metric}; it must be {' or '.join(sorted(wanted))}"
            raise IndexBackendUnavailableError(self.name, reason)
        return stats.dimension

    async def close(self) -> None:
        """Close the clients (each is closed even if the other fails)."""
        index, client, self._index, self._client = self._index, self._client, None, None
        try:
            if index is not None:
                await index.close()
        finally:
            if client is not None:
                await client.close()

    def _check_dimensions(self, space: EmbeddingSpace) -> None:
        """Refuse a space whose vectors the index cannot hold.

        Args:
            space: The space.

        Raises:
            IndexBackendUnavailableError: The model has more dimensions than the index.
        """
        if space.spec.dimensions > self._open_dimension():
            reason = (
                f"the index holds {self._dimension}-dimension vectors, the embedding model "
                f"{space.spec.model!r} makes {space.spec.dimensions}: use an index of at least "
                f"{space.spec.dimensions} dimensions"
            )
            raise IndexBackendUnavailableError(self.name, reason)

    def _open(self) -> AsyncIndex:
        """Return the index's client.

        Returns:
            The data-plane client.

        Raises:
            IndexBackendUnavailableError: ``open`` was not called, or failed.
        """
        if self._index is None:
            raise IndexBackendUnavailableError(self.name, "not connected")
        return self._index

    def _open_dimension(self) -> int:
        """Return the index's dimension.

        Returns:
            The dimension ``open`` read.
        """
        self._open()
        return self._dimension
