"""The vectors of a search across libraries: the versions they cover and the nearest chunks."""

from collections.abc import Mapping, Sequence

from exactdocs.retrieval.constants._spending import (
    SPEND_INSTANCE_ID,
    SPEND_SCOPE_EMBEDDING,
    SPEND_SCOPE_INSTANCE,
    SPEND_SCOPE_USER,
)
from exactdocs.retrieval.errors import (
    InvalidVectorError,
    RetiredEmbeddingSpaceError,
    UnknownEmbeddingSpaceError,
    VectorDimensionError,
    VectorStoreUnavailableError,
)
from exactdocs.retrieval.models import (
    EmbeddingSpace,
    EmbeddingSpaceId,
    FallbackReason,
    SearchableVersion,
    TagFilter,
    VectorHit,
)
from exactdocs.retrieval.ports.driven import VectorIndex
from exactdocs.retrieval.use_cases._embedding import EmbeddingRuns


async def covered_manifests(
    runs: EmbeddingRuns, space: EmbeddingSpace | None, scope: Mapping[str, SearchableVersion]
) -> tuple[list[str], tuple[str, ...]]:
    """Split the versions searched into those the vectors can rank and the libraries left out.

    Args:
        runs: The embedding model and which versions its space covers.
        space: The configured model's space, if it has one.
        scope: The versions searched, by manifest.

    Returns:
        The manifests with AI on that the space covers, and the libraries of the others, sorted.
    """
    covered: list[str] = []
    without: list[str] = []
    for manifest, version in scope.items():
        ai = await runs.providers.library_modes.ai_of(version.library)
        if ai.enabled and space is not None and await runs.covers(space, manifest):
            covered.append(manifest)
        else:
            without.append(version.library)
    return covered, tuple(sorted(without))


async def nearest_in(
    vectors: VectorIndex,
    space: EmbeddingSpaceId,
    manifests: Sequence[str],
    vector: Sequence[float],
    tag_filter: TagFilter,
    depth: int,
) -> list[tuple[str, VectorHit]] | FallbackReason:
    """Find each manifest's chunks nearest to a query vector.

    Args:
        vectors: The vector store.
        space: The space searched.
        manifests: The manifests searched.
        vector: The query's vector.
        tag_filter: Which chunks may be returned.
        depth: How many chunks of each manifest at most.

    Returns:
        ``(manifest, hit)`` of every chunk found, in no particular order, or why the store could
        not search.
    """
    try:
        return [
            (manifest, hit)
            for manifest in manifests
            for hit in await vectors.nearest(space, manifest, vector, tag_filter, depth)
        ]
    except UnknownEmbeddingSpaceError, RetiredEmbeddingSpaceError:
        return FallbackReason.EMBEDDING_IN_PROGRESS  # retired by a switch of models meanwhile
    except VectorStoreUnavailableError:
        return FallbackReason.VECTOR_STORE_UNAVAILABLE
    except VectorDimensionError, InvalidVectorError:
        return FallbackReason.EMBEDDING_UNAVAILABLE


def cross_library_embedding_scopes(caller: str | None) -> tuple[tuple[str, str], ...]:
    """Name the ledger scopes the query embedding of a search across libraries counts to.

    It is made once for every library searched, so it counts to no one library: to the embedding
    budget, the instance and the caller.

    Args:
        caller: The account searching; ``None`` for a stdio MCP process.

    Returns:
        (kind, ID) of each scope.
    """
    scopes = [(SPEND_SCOPE_EMBEDDING, SPEND_INSTANCE_ID), (SPEND_SCOPE_INSTANCE, SPEND_INSTANCE_ID)]
    if caller is not None:
        scopes.append((SPEND_SCOPE_USER, caller))
    return tuple(scopes)
