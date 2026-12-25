"""What each collection holds, counted by Qdrant."""

from collections.abc import Sequence
from dataclasses import dataclass

from qdrant_client import models

from exactdocs.retrieval.adapters.driven.qdrant_index._collections import QdrantCollections
from exactdocs.retrieval.constants._vector_databases import QDRANT_FACET_LIMIT
from exactdocs.retrieval.models import EmbeddingSpaceId, HeldVersion


@dataclass(slots=True, kw_only=True)  # conventions: allow-mutable-dataclass -- holds its client
class QdrantCoverage(QdrantCollections):
    """The versions a space holds, and how many points of each."""

    async def held(self, space_id: EmbeddingSpaceId, library: str | None) -> Sequence[HeldVersion]:
        """Count the space's points per version (facets on the indexed payload fields).

        Args:
            space_id: The space.
            library: Only this library's, if given.

        Returns:
            One per version held, by manifest ID; empty for an unknown space.
        """
        collection = self._name(space_id)
        if not await self._exists(collection):
            return []
        libraries = [library] if library is not None else await self._facet(collection, "library")
        held = [
            HeldVersion(manifest_id=manifest_id, library=name, entries=count)
            for name in libraries
            for manifest_id, count in (
                await self._counts(collection, "manifest_id", "library", name)
            ).items()
        ]
        return sorted(held, key=lambda h: h.manifest_id)

    async def _facet(self, collection: str, key: str) -> list[str]:
        """List the distinct values of an indexed payload field.

        Args:
            collection: The collection.
            key: The field.

        Returns:
            Its values.
        """
        found = await self._call(
            self._open().facet(collection, key=key, limit=QDRANT_FACET_LIMIT, exact=True)
        )
        return [str(hit.value) for hit in found.hits]

    async def _counts(self, collection: str, key: str, where: str, value: str) -> dict[str, int]:
        """Count the points per value of a field, among those whose ``where`` field is ``value``.

        Args:
            collection: The collection.
            key: The field counted by.
            where: The field filtered on.
            value: Its value.

        Returns:
            The exact count of each value held.
        """
        found = await self._call(
            self._open().facet(
                collection,
                key=key,
                facet_filter=models.Filter(
                    must=[models.FieldCondition(key=where, match=models.MatchValue(value=value))]
                ),
                limit=QDRANT_FACET_LIMIT,
                exact=True,
            )
        )
        return {str(hit.value): hit.count for hit in found.hits if hit.count}
