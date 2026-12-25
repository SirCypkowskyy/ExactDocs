"""The vector backend that also answers hybrid searches, with ``$rankFusion`` or without."""

import logging
from collections.abc import Sequence
from dataclasses import dataclass, field

from pymongo.errors import OperationFailure, PyMongoError

from exactdocs.retrieval.adapters.driven.mongodb_index._documents import Document
from exactdocs.retrieval.adapters.driven.mongodb_index._errors import failure_reason
from exactdocs.retrieval.adapters.driven.mongodb_index._queries import (
    any_word,
    ranked_hits,
    row_hit,
    vector_filter,
)
from exactdocs.retrieval.adapters.driven.mongodb_index._vectors import MongoVectorBackend
from exactdocs.retrieval.constants._modes import RRF_DEPTH
from exactdocs.retrieval.constants._search_servers import (
    MONGODB_AUTH_FAILED,
    MONGODB_SEARCH_INDEX,
    MONGODB_TIE_MARGIN,
    MONGODB_UNAUTHORIZED,
    MONGODB_UNKNOWN_STAGE,
)
from exactdocs.retrieval.errors import IndexBackendUnavailableError
from exactdocs.retrieval.models import (
    BackendHit,
    EmbeddingSpace,
    TagFilter,
    TextQuery,
    fuse_across_manifests,
)

logger = logging.getLogger(__package__)


@dataclass(slots=True, kw_only=True)  # conventions: allow-mutable-dataclass -- holds its client
class MongoHybridVectorBackend(MongoVectorBackend):
    """``MongoVectorBackend`` with ``NativeHybrid``: a space's documents carry the words too.

    ``hybrid`` is one ``$rankFusion`` stage where the server has it (MongoDB 8.1 or later, found
    at ``open``); otherwise the backend runs ``$search`` and ``$vectorSearch`` and fuses them
    with ExactDocs' reciprocal rank fusion.
    """

    rank_fusion: bool = field(default=False, init=False)
    """Whether the server has ``$rankFusion`` (asked at ``open``)."""

    @property
    def words(self) -> bool:
        """Whether a space's documents carry the words too: always, here."""
        return True

    async def open(self) -> None:
        """Connect, check the server answers, and ask whether it has ``$rankFusion``.

        Raises:
            IndexBackendUnavailableError: The server does not answer or refuses the credentials.
        """
        await MongoVectorBackend.open(self)
        probe = [{"$rankFusion": {"input": {"pipelines": {"probe": [{"$sort": {"_id": 1}}]}}}}]
        try:
            cursor = await self._db[self.collection].aggregate([*probe, {"$limit": 1}])
            await cursor.to_list()
        except OperationFailure as error:
            if error.code in {MONGODB_UNAUTHORIZED, MONGODB_AUTH_FAILED}:
                reason = failure_reason(error, self.hidden)
                raise IndexBackendUnavailableError(self.name, reason) from error
            self.rank_fusion = False
            how = "unknown stage" if error.code == MONGODB_UNKNOWN_STAGE else f"code {error.code}"
            logger.info("MongoDB has no $rankFusion (%s): hybrid search fuses in ExactDocs", how)
        except PyMongoError as error:
            raise IndexBackendUnavailableError(
                self.name, failure_reason(error, self.hidden)
            ) from error
        else:
            self.rank_fusion = True

    async def hybrid(
        self,
        space: EmbeddingSpace,
        manifest_ids: Sequence[str],
        query: TextQuery,
        vector: Sequence[float],
        tag_filter: TagFilter,
        limit: int,
    ) -> Sequence[BackendHit]:
        """Rank the versions' documents by the query's words and its vector together.

        Args:
            space: The space.
            manifest_ids: The versions searched.
            query: The query and its terms (may have none: only the vector counts then).
            vector: The query's vector.
            tag_filter: Which chunks may be returned; applied before ranking.
            limit: The most hits.

        Returns:
            The fused hits, best first (reciprocal rank fusion); ties by chunk, then manifest ID.
        """
        if not manifest_ids or limit < 1:
            return []
        depth = max(RRF_DEPTH, limit)
        collection = self._collection(space.id)
        if not self.rank_fusion:
            words = await self._search(collection, manifest_ids, query.terms, tag_filter, depth)
            near = await self.nearest(space, manifest_ids, vector, tag_filter, depth)
            fused = fuse_across_manifests(
                [(h.manifest_id, h.chunk_id) for h in words],
                [(h.manifest_id, h.chunk_id) for h in near],
            )
            return [
                BackendHit(manifest_id=f.manifest_id, chunk_id=f.chunk_id, score=f.score)
                for f in fused[:limit]
            ]
        stage = self._vector_stage(vector, vector_filter(manifest_ids, tag_filter), depth)
        pipelines: Document = {"vectors": [{"$vectorSearch": stage}]}
        if query.terms:
            words = {"index": MONGODB_SEARCH_INDEX} | any_word(
                manifest_ids, query.terms, tag_filter
            )
            pipelines["words"] = [{"$search": words}, {"$limit": depth}]
        shown = {"_id": 0, "manifest_id": 1, "chunk_id": 1, "score": {"$meta": "score"}}
        rows = await self._aggregate(
            collection,
            [
                {"$rankFusion": {"input": {"pipelines": pipelines}}},
                {"$limit": limit + MONGODB_TIE_MARGIN},
                {"$project": shown},
            ],
        )
        return ranked_hits([row_hit(r) for r in rows], limit)
