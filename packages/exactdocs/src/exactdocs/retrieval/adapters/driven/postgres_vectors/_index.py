"""The vector index: the vectors, written and read back, and the search."""

import json
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field

from sqlalchemy import bindparam, text
from sqlalchemy.exc import ProgrammingError
from sqlalchemy.ext.asyncio import AsyncConnection

from exactdocs.retrieval.adapters.driven.postgres_vectors._coverage import PostgresVectorCoverage
from exactdocs.retrieval.adapters.driven.postgres_vectors._queries import for_space
from exactdocs.retrieval.adapters.driven.vector_tables import chunk_ids
from exactdocs.retrieval.constants._indexes._postgres import POSTGRES_TAG_CONDITIONS
from exactdocs.retrieval.constants._indexes._vectors import (
    _PG_VECTOR_NEAREST,
    _PG_VECTOR_READ,
    _PG_VECTOR_UPSERT,
    _VECTOR_DELETE,
    VECTOR_BATCH,
)
from exactdocs.retrieval.errors import VectorStoreUnavailableError
from exactdocs.retrieval.kinds import VectorStoreRequirement
from exactdocs.retrieval.models import (
    ChunkId,
    ChunkKey,
    EmbeddingSpaceId,
    TagFilter,
    VectorHit,
    as_float32,
    checked_vector,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class PostgresVectorIndex(PostgresVectorCoverage):
    """Implements ``ports.driven.VectorIndex`` with pgvector.

    What a check found is kept for the life of the process (a search asks at every call): once
    the extension is there it stays, and an operator who installs it after a failed check
    restarts the server. A failure that may pass (the database unreachable) is not kept.
    """

    _dimensions: dict[EmbeddingSpaceId, int] = field(default_factory=dict)
    """The dimensions of each space searched (a spec never changes)."""

    def requirement(self) -> VectorStoreRequirement:
        """Name what the store needs.

        Returns:
            The extension, ``vector``.
        """
        return VectorStoreRequirement.PGVECTOR

    async def available(self) -> bool:
        """Find pgvector's extension, or create it, once; and say whether the store can search.

        Returns:
            False when the ``[ai]`` extra is missing, or the extension is not in the database and
            this role may not (or the server cannot) create it.
        """
        try:
            await self._schema()
        except VectorStoreUnavailableError:
            return False
        return True

    async def insert_rows(
        self,
        connection: AsyncConnection,
        space_id: EmbeddingSpaceId,
        rows: Sequence[tuple[int, Sequence[float]]],
    ) -> None:
        """Insert vectors keyed by ``retrieval_chunks.id`` into a space's table, in ``connection``.

        The move from SQLite (#698) copies the chunks with their IDs, so their vectors need no
        lookup by chunk key, as ``upsert`` does.

        Args:
            connection: The caller's transaction.
            space_id: The space, whose table ``create_table`` created.
            rows: Each chunk's row ID and its vector.
        """
        if not rows:
            return
        statement = text(
            for_space(_PG_VECTOR_UPSERT, space_id, schema=await self._schema())
        ).bindparams(bindparam("embedding", type_=self.vector_type()))
        await connection.execute(
            statement, [{"key": key, "embedding": list(vector)} for key, vector in rows]
        )

    async def upsert(
        self, space_id: EmbeddingSpaceId, vectors: Mapping[ChunkKey, Sequence[float]]
    ) -> int:
        """Store or replace the vectors of the chunks that exist, all in one transaction.

        Args:
            space_id: The space.
            vectors: The vector of each chunk.

        Returns:
            How many were stored.
        """
        # Everything that needs no turn comes first: finding the extension may take one, and
        # checking the vectors should not keep the other writers waiting.
        dimensions = await self._dimensions_of(space_id)
        checked = {k: checked_vector(v, dimensions) for k, v in vectors.items()}
        schema = await self._schema()
        statement = text(for_space(_PG_VECTOR_UPSERT, space_id, schema=schema)).bindparams(
            bindparam("embedding", type_=self.vector_type())
        )
        async with self._write() as connection:
            await self._live(connection, space_id)  # not retired meanwhile
            ids = await chunk_ids(connection, list(checked))
            rows = [{"key": ids[k], "embedding": list(checked[k])} for k in checked if k in ids]
            if rows:
                await connection.execute(statement, rows)
        return len(rows)

    async def delete(self, space_id: EmbeddingSpaceId, keys: Collection[ChunkKey]) -> int:
        """Delete the vectors of these chunks.

        Args:
            space_id: The space.
            keys: The chunks.

        Returns:
            How many were deleted.
        """
        async with self._write() as connection:
            await self._live(connection, space_id)
            ids = list((await chunk_ids(connection, list(set(keys)))).values())
            statement = text(for_space(_VECTOR_DELETE, space_id)).bindparams(
                bindparam("keys", expanding=True)
            )
            gone = 0
            for start in range(0, len(ids), VECTOR_BATCH):
                batch = ids[start : start + VECTOR_BATCH]
                gone += (await connection.execute(statement, {"keys": batch})).rowcount
        return gone

    async def stored(
        self, space_id: EmbeddingSpaceId, keys: Collection[ChunkKey]
    ) -> Mapping[ChunkKey, tuple[float, ...]]:
        """Read back the vectors of these chunks (what an external copy is written from).

        Args:
            space_id: The space.
            keys: The chunks.

        Returns:
            Each vector found, by chunk, as ``real`` (float32) values.
        """
        statement = text(for_space(_PG_VECTOR_READ, space_id)).bindparams(
            bindparam("keys", expanding=True)
        )
        async with self.engine.connect() as connection:
            await self._live(connection, space_id)
            ids = await chunk_ids(connection, list(set(keys)))
            by_id = {row_id: key for key, row_id in ids.items()}
            found: dict[ChunkKey, tuple[float, ...]] = {}
            listed = list(by_id)
            for start in range(0, len(listed), VECTOR_BATCH):
                batch = listed[start : start + VECTOR_BATCH]
                for row in await connection.execute(statement, {"keys": batch}):
                    # `real` comes back as its shortest decimal: round to the float32 kept
                    found[by_id[row.chunk_key]] = as_float32([float(v) for v in row.embedding])
        return found

    async def nearest(
        self,
        space_id: EmbeddingSpaceId,
        manifest_id: str,
        query: Sequence[float],
        tag_filter: TagFilter,
        limit: int,
    ) -> Sequence[VectorHit]:
        """Rank the manifest's chunks by cosine distance, in SQL.

        Args:
            space_id: The space.
            manifest_id: The manifest.
            query: The query's vector.
            tag_filter: Which chunks may be returned.
            limit: How many hits at most.

        Returns:
            The nearest chunks, nearest first, ties by chunk ID.

        Raises:
            ProgrammingError: The query failed although the space is not retired (a retired space
                raises ``RetiredEmbeddingSpaceError`` instead).
        """
        schema = await self._schema()
        checked = checked_vector(query, await self._dimensions_of(space_id))
        async with self.engine.connect() as connection:
            tags = POSTGRES_TAG_CONDITIONS[tag_filter.match if tag_filter.tags else None]
            statement = text(
                for_space(_PG_VECTOR_NEAREST, space_id, schema=schema, tags=tags)
            ).bindparams(bindparam("query", type_=self.vector_type()))
            params: dict[str, object] = {
                "query": list(checked),
                "manifest": manifest_id,
                "limit": limit,
            }
            if tag_filter.tags:
                params["tags"] = json.dumps(list(tag_filter.tags))
            try:
                rows = (await connection.execute(statement, params)).all()
            except ProgrammingError:  # the table is gone: the space was retired meanwhile
                await connection.rollback()
                await self._live(connection, space_id)
                raise
        return [VectorHit(chunk_id=ChunkId(r.chunk_id), distance=r.distance) for r in rows]

    async def _dimensions_of(self, space_id: EmbeddingSpaceId) -> int:
        """Return a space's dimensions, read once (a spec never changes).

        Args:
            space_id: The space.

        Returns:
            Its dimensions.
        """
        if space_id not in self._dimensions:
            async with self.engine.connect() as connection:
                space = await self._live(connection, space_id)
            self._dimensions[space_id] = space.spec.dimensions
        return self._dimensions[space_id]
