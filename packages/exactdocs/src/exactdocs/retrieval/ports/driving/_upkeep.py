"""Storing, retagging and deleting chunks, and keeping the indexes built from them in step."""

from typing import Protocol

from exactdocs.retrieval.dtos import (
    ChunkSetsOut,
    CollectChunksCommand,
    DiscardPendingChunksCommand,
    ExternalIndexScope,
    GetChunkSetsQuery,
    IndexDriftOut,
    IndexedManifestOut,
    IndexManifestCommand,
    PrunedHypothesesOut,
    RebuiltIndexOut,
    RebuiltVersionsOut,
    RemoveChunksCommand,
    RemovedChunks,
    RetagArticlesCommand,
    RetaggedChunks,
    SearchIndexStateOut,
    VectorStoreStateOut,
)


class IndexManifest(Protocol):
    """Store the chunks of a catalog manifest, invisible until the catalog activates it.

    Idempotent: a manifest ID that is already indexed changes nothing and returns the same IDs.
    Raises ``DuplicateChunkError`` when two chunks of an article would share an ID.
    """

    async def __call__(self, command: IndexManifestCommand) -> IndexedManifestOut:
        """Run the use case.

        Args:
            command: The manifest and the chunks of each of its articles.

        Returns:
            The chunk IDs of every article and how many chunk sets were new.
        """
        ...


class GetChunkSets(Protocol):
    """Return the stored chunks of blobs chunked under one config; unknown blobs are left out.

    This is how an importer skips chunking a blob that an earlier import already chunked.
    """

    async def __call__(self, query: GetChunkSetsQuery) -> ChunkSetsOut:
        """Run the use case.

        Args:
            query: The chunking config and the blobs.

        Returns:
            The stored chunks of each blob that has them.
        """
        ...


class DiscardPendingChunks(Protocol):
    """Delete the chunk rows of manifests that never became active (never "all")."""

    async def __call__(self, command: DiscardPendingChunksCommand) -> RemovedChunks:
        """Run the use case.

        Args:
            command: Which manifests: by ID, by library or by age.

        Returns:
            What was deleted.
        """
        ...


class CollectChunks(Protocol):
    """Delete chunk rows of manifests the catalog collected, then unused chunk sets."""

    async def __call__(self, command: CollectChunksCommand) -> RemovedChunks:
        """Run the use case.

        Args:
            command: The grace period.

        Returns:
            What was deleted.
        """
        ...


class RemoveChunks(Protocol):
    """Delete the chunk rows and unused chunk sets of manifests the catalog no longer knows.

    A manifest the catalog still knows (in any state) is kept, whatever the caller says. Unlike
    ``CollectChunks`` it needs no grace period: the caller names IDs the catalog just deleted.
    """

    async def __call__(self, command: RemoveChunksCommand) -> RemovedChunks:
        """Run the use case.

        Args:
            command: The manifests the catalog deleted.

        Returns:
            What was deleted.
        """
        ...


class RetagArticles(Protocol):
    """Copy an article's current tags onto its chunk rows in one manifest (no re-chunking).

    Tags change outside an import (a user tags an article by hand); the chunk rows hold a copy
    so a search can filter by tag. Unknown manifests and paths change nothing.
    """

    async def __call__(self, command: RetagArticlesCommand) -> RetaggedChunks:
        """Run the use case.

        Args:
            command: The manifest and each article's current tags.

        Returns:
            How many chunk rows got other tags.
        """
        ...


class GetSearchIndexState(Protocol):
    """Say which format the search index is in and whether ``RebuildSearchIndex`` is needed."""

    async def __call__(self) -> SearchIndexStateOut:
        """Run the use case.

        Returns:
            The stored and current formats, and the engine that answers.
        """
        ...


class GetVectorStoreState(Protocol):
    """Say whether the vector store can search, once an embedding model is configured."""

    async def __call__(self) -> VectorStoreStateOut:
        """Run the use case.

        Returns:
            What the store needs, and whether it has it (not checked without an embedding model).
        """
        ...


class RebuildSearchIndex(Protocol):
    """Rebuild the search index from the stored chunks while the old one keeps answering.

    No import runs again: the chunks are already stored. Needed after a release whose notes say
    "requires reindex"; harmless otherwise.
    """

    async def __call__(self) -> RebuiltIndexOut:
        """Run the use case.

        Returns:
            The format the index is now in and how many chunks it holds.
        """
        ...


class CheckExternalIndexes(Protocol):
    """Compare the external search and vector backends with the stored chunks (#352).

    Reports every version a backend lost (``missing``), holds only in part (``incomplete``) or
    still holds after the database removed it (``orphaned``). Nothing is checked, and nothing
    drifts, when every index lives in the database.
    """

    async def __call__(self, scope: ExternalIndexScope) -> IndexDriftOut:
        """Run the use case.

        Args:
            scope: Which versions to check.

        Returns:
            What drifted.
        """
        ...


class RebuildExternalIndexes(Protocol):
    """Write the stored chunks (and their stored vectors) to the external backends again (#352).

    Every indexed version, or one library's, or one version's; versions the database no longer
    has are deleted from the backends when nothing narrows the scope. Nothing is imported or
    embedded again: everything comes from the database. Safe while serving and to repeat.
    """

    async def __call__(self, scope: ExternalIndexScope) -> RebuiltVersionsOut:
        """Run the use case.

        Args:
            scope: Which versions to write.

        Returns:
            What was written.

        Raises:
            UnknownIndexVersionError: ``scope.version`` names no indexed version.
        """
        ...


class PruneHypotheses(Protocol):
    """Delete HyDE's and the agentic cache's answers past their TTL or of retired models.

    Run once a day by the server (one process on PostgreSQL), and by every collection.
    """

    async def __call__(self) -> PrunedHypothesesOut:
        """Run the use case.

        Returns:
            How many answers were deleted.
        """
        ...
