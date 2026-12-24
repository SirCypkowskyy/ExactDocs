"""Counting the chunks that have a vector in a space, and those that lack one."""

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass

from sqlalchemy import bindparam, text

from exactdocs.retrieval.adapters.driven.postgres_vectors._queries import for_space
from exactdocs.retrieval.adapters.driven.postgres_vectors._spaces import PostgresVectorSpaces
from exactdocs.retrieval.constants._indexes._vectors import (
    _PG_VECTOR_PENDING,
    _VECTOR_ABSENT,
    _VECTOR_COVERAGE,
    _VECTOR_COVERAGE_MANY,
    _VECTOR_MISSING,
    _VECTOR_MISSING_COUNT,
    _VECTOR_PENDING_ARTICLES,
)
from exactdocs.retrieval.models import (
    ChunkKey,
    EmbeddingSpaceId,
    PendingArticle,
    PendingChunks,
    VectorCoverage,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class PostgresVectorCoverage(PostgresVectorSpaces):
    """What ``PostgresVectorIndex`` counts and lists of a space's chunks, with plain SQL."""

    async def coverage(self, space_id: EmbeddingSpaceId, manifest_id: str) -> VectorCoverage:
        """Count the manifest's chunk rows and those with a vector, in one query.

        Args:
            space_id: The space.
            manifest_id: The manifest.

        Returns:
            The counts.
        """
        statement = text(for_space(_VECTOR_COVERAGE, space_id))
        async with self.engine.connect() as connection:
            await self._live(connection, space_id)
            row = (await connection.execute(statement, {"manifest": manifest_id})).one()
        return VectorCoverage(chunks=row.chunks, embedded=row.embedded)

    async def coverage_many(
        self, space_id: EmbeddingSpaceId, manifest_ids: Collection[str]
    ) -> Mapping[str, VectorCoverage]:
        """Count the chunk rows of these manifests and those with a vector, in one query.

        Args:
            space_id: The space.
            manifest_ids: The manifests.

        Returns:
            The counts per manifest that has chunks.
        """
        if not manifest_ids:
            return {}
        statement = text(for_space(_VECTOR_COVERAGE_MANY, space_id)).bindparams(
            bindparam("manifests", expanding=True)
        )
        async with self.engine.connect() as connection:
            await self._live(connection, space_id)
            rows = await connection.execute(statement, {"manifests": list(manifest_ids)})
            return {
                r.manifest_id: VectorCoverage(chunks=r.chunks, embedded=r.embedded) for r in rows
            }

    async def missing(
        self, space_id: EmbeddingSpaceId, manifest_id: str, limit: int
    ) -> Sequence[ChunkKey]:
        """Return keys of the manifest's chunks without a vector, sorted.

        Args:
            space_id: The space.
            manifest_id: The manifest.
            limit: How many at most.

        Returns:
            The keys.
        """
        statement = text(for_space(_VECTOR_MISSING, space_id))
        async with self.engine.connect() as connection:
            await self._live(connection, space_id)
            rows = await connection.execute(statement, {"manifest": manifest_id, "limit": limit})
            return [(r.blob_sha, r.config_hash, r.position) for r in rows]

    async def count_missing(self, space_id: EmbeddingSpaceId, manifest_id: str) -> int:
        """Count the manifest's chunks without a vector, each once, in one query.

        Args:
            space_id: The space.
            manifest_id: The manifest.

        Returns:
            The count.
        """
        statement = text(for_space(_VECTOR_MISSING_COUNT, space_id))
        async with self.engine.connect() as connection:
            await self._live(connection, space_id)
            return int(
                (await connection.execute(statement, {"manifest": manifest_id})).scalar_one()
            )

    async def pending(
        self, space_id: EmbeddingSpaceId | None, manifest_ids: Collection[str]
    ) -> PendingChunks:
        """Count the distinct chunks of these manifests without a vector in the space, in SQL.

        Plain SQL over the chunk tables: it needs no extension, so an estimate works before
        pgvector is installed.

        Args:
            space_id: The space; ``None`` counts every chunk.
            manifest_ids: The manifests.

        Returns:
            The chunks and the characters of their text and heading paths.
        """
        if not manifest_ids:
            return PendingChunks(chunks=0, characters=0)
        missing = "" if space_id is None else for_space(_VECTOR_ABSENT, space_id)
        statement = text(_PG_VECTOR_PENDING.format(missing=missing)).bindparams(
            bindparam("manifests", expanding=True)
        )
        by_article = text(_VECTOR_PENDING_ARTICLES.format(missing=missing)).bindparams(
            bindparam("manifests", expanding=True)
        )
        params = {"manifests": sorted(set(manifest_ids))}
        async with self.engine.connect() as connection:
            if space_id is not None:
                await self._live(connection, space_id)
            row = (await connection.execute(statement, params)).one()
            articles = (await connection.execute(by_article, params)).all()
        return PendingChunks(
            chunks=int(row.chunks),
            characters=int(row.characters),
            articles=tuple(
                PendingArticle(
                    manifest_id=a.manifest_id, article_path=a.article_path, chunks=int(a.chunks)
                )
                for a in articles
            ),
        )
