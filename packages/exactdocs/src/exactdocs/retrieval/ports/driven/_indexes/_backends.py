"""External index backends: what every backend has, and the full-text and vector kinds."""

from collections.abc import Collection, Mapping, Sequence
from typing import Protocol

from exactdocs.retrieval.models import (
    BackendHit,
    BackendNeighbour,
    ChunkId,
    EmbeddingSpace,
    EmbeddingSpaceId,
    HeldVersion,
    IndexedManifest,
    IndexEntry,
    TagFilter,
    TextQuery,
)


class IndexBackend(Protocol):
    """What every external index backend has: a name, and a connection opened at start.

    An adapter is one module in ``adapters/driven`` (its client library behind an optional
    extra), registered in ``bootstrap/indexes/backends.py``, passing the shared contract suites
    (``tests/retrieval/test_search_index.py``, ``test_vector_index.py``,
    ``test_index_backends.py``). It holds derived data only: everything in it is rebuilt from
    the database by ``exactdocs index rebuild``.
    """

    @property
    def name(self) -> str:
        """The backend's registered name (``memory``, ``qdrant``...), for messages."""
        ...

    async def open(self) -> None:
        """Connect and check the backend answers; called once when the instance starts.

        Raises:
            IndexBackendUnavailableError: It cannot be reached (startup then fails, naming it).
        """
        ...

    async def close(self) -> None:
        """Release the connection; called once when the instance stops."""
        ...


class SearchBackend(IndexBackend, Protocol):
    """An external full-text index: every version's chunks, each version apart (#352).

    Version isolation: every entry carries its manifest ID and every search names the manifests
    it may look at; nothing of another version is ever returned. Every method may raise
    ``IndexBackendUnavailableError``; the domain retries a write, then fails the job.
    """

    async def put(self, manifest: IndexedManifest, entries: Sequence[IndexEntry]) -> None:
        """Add or replace these entries of the version (keyed by manifest and chunk ID).

        Idempotent: putting the same entries again changes nothing. Called once per page of a
        version (``EXTERNAL_PAGE`` entries), so it never replaces the version's other entries.

        Args:
            manifest: The version.
            entries: Some of its entries, all of this manifest.

        Raises:
            IndexBackendUnavailableError: The backend did not take them.
        """
        ...

    async def delete(self, manifest_ids: Collection[str]) -> None:
        """Delete every entry of these versions; unknown ones are ignored.

        Args:
            manifest_ids: The versions.

        Raises:
            IndexBackendUnavailableError: The backend did not delete them.
        """
        ...

    async def held(self, library: str | None) -> Sequence[HeldVersion]:
        """List the versions the backend holds entries of, and how many (the drift check).

        Args:
            library: Only this library's (lower case); every library's when ``None``.

        Returns:
            One entry per version held.

        Raises:
            IndexBackendUnavailableError: The backend did not answer.
        """
        ...

    async def search(
        self, manifest_ids: Sequence[str], query: TextQuery, tag_filter: TagFilter, limit: int
    ) -> Sequence[BackendHit]:
        """Return at most ``limit`` entries of these versions that match, best first.

        The tag filter applies before ranking. Ties are broken by chunk ID, then manifest ID.
        An entry of two versions (one blob) is a hit for each, with the same score.

        Args:
            manifest_ids: The versions searched; none gives no hits.
            query: The query and its terms.
            tag_filter: Which tags a chunk's article must carry.
            limit: The most hits.

        Returns:
            The hits, best first.

        Raises:
            IndexBackendUnavailableError: The backend did not answer.
        """
        ...

    async def count(
        self, manifest_ids: Sequence[str], query: TextQuery, tag_filter: TagFilter
    ) -> Mapping[str, int]:
        """Return how many entries of each version match, uncapped; zero counts are left out.

        Args:
            manifest_ids: The versions searched.
            query: The query and its terms.
            tag_filter: Which tags a chunk's article must carry.

        Returns:
            How many entries match, by manifest ID.

        Raises:
            IndexBackendUnavailableError: The backend did not answer.
        """
        ...


class VectorBackend(IndexBackend, Protocol):
    """An external vector index: each embedding space's vectors, per version (#352).

    The database's store keeps every vector (the embedding is paid once); the backend holds a
    copy per version and answers ``nearest``. Spaces never mix: a search names its space.
    """

    async def put(
        self, space: EmbeddingSpace, manifest: IndexedManifest, entries: Sequence[IndexEntry]
    ) -> None:
        """Add or replace these entries (each with its vector) of the version in the space.

        The space's dimensions and metric are in ``space.spec``; a backend creates what it needs
        for a space on its first put.

        Args:
            space: The space.
            manifest: The version.
            entries: Some of its entries, each with a vector of the space's dimensions.

        Raises:
            IndexBackendUnavailableError: The backend did not take them.
        """
        ...

    async def remove(
        self, space_id: EmbeddingSpaceId, manifest_id: str, chunk_ids: Collection[ChunkId]
    ) -> None:
        """Delete some entries of one version in one space; unknown ones are ignored.

        Args:
            space_id: The space.
            manifest_id: The version.
            chunk_ids: The chunks.

        Raises:
            IndexBackendUnavailableError: The backend did not delete them.
        """
        ...

    async def delete(self, manifest_ids: Collection[str]) -> None:
        """Delete every entry of these versions, in every space.

        Args:
            manifest_ids: The versions.

        Raises:
            IndexBackendUnavailableError: The backend did not delete them.
        """
        ...

    async def drop_space(self, space_id: EmbeddingSpaceId) -> None:
        """Delete a retired space and every entry in it; a no-op for an unknown space.

        Args:
            space_id: The space.

        Raises:
            IndexBackendUnavailableError: The backend did not drop it.
        """
        ...

    async def held(self, space_id: EmbeddingSpaceId, library: str | None) -> Sequence[HeldVersion]:
        """List the versions the space holds entries of, and how many (the drift check).

        Args:
            space_id: The space.
            library: Only this library's (lower case); every library's when ``None``.

        Returns:
            One entry per version held; empty for an unknown space.

        Raises:
            IndexBackendUnavailableError: The backend did not answer.
        """
        ...

    async def nearest(
        self,
        space: EmbeddingSpace,
        manifest_ids: Sequence[str],
        query: Sequence[float],
        tag_filter: TagFilter,
        limit: int,
    ) -> Sequence[BackendNeighbour]:
        """Return the entries of these versions nearest to ``query``, nearest first.

        Exact or approximate, as the backend does it; ties are broken by chunk ID. The tag
        filter applies before ranking; an unknown space or version gives no hits.

        Args:
            space: The space; ``query`` comes from its model and has its dimensions.
            manifest_ids: The versions searched.
            query: The query's vector.
            tag_filter: Which chunks may be returned.
            limit: How many hits at most.

        Returns:
            The nearest entries with their cosine distances.

        Raises:
            IndexBackendUnavailableError: The backend did not answer.
        """
        ...
