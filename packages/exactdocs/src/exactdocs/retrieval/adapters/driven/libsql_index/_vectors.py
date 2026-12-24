"""The vector backend: entries written to a space, and the search through its index."""

import json
import math
from collections.abc import Collection, Sequence
from dataclasses import dataclass

from exactdocs.retrieval.adapters.driven.libsql_index._engines import Row, Statement, StatementError
from exactdocs.retrieval.adapters.driven.libsql_index._queries import placeholders, tag_condition
from exactdocs.retrieval.adapters.driven.libsql_index._rows import held_versions, packed
from exactdocs.retrieval.adapters.driven.libsql_index._spaces import LibsqlSpaces
from exactdocs.retrieval.constants._embedded import (
    LIBSQL_ANN_MAX_CANDIDATES,
    LIBSQL_ANN_OVERFETCH,
    LIBSQL_HELD,
    LIBSQL_NEAREST_INDEX,
    LIBSQL_NEAREST_SCAN,
    LIBSQL_NEAREST_SIZES,
    LIBSQL_SPACE_IDS,
    LIBSQL_VECTOR_DELETE,
    LIBSQL_VECTOR_PUT,
    LIBSQL_VECTOR_REMOVE,
)
from exactdocs.retrieval.models import (
    BackendNeighbour,
    ChunkId,
    EmbeddingSpace,
    EmbeddingSpaceId,
    HeldVersion,
    IndexedManifest,
    IndexEntry,
    TagFilter,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class LibsqlVectorBackend(LibsqlSpaces):
    """Implements ``ports.driven.VectorBackend`` with libSQL's native vectors and vector index."""

    async def put(
        self, space: EmbeddingSpace, manifest: IndexedManifest, entries: Sequence[IndexEntry]
    ) -> None:
        """Add or replace the entries in the space's table, creating it on the first put.

        Args:
            space: The space.
            manifest: The version.
            entries: Some of its entries, each with a vector.

        Raises:
            StatementError: A statement failed (a missing table is not an error here).
        """
        sql = LIBSQL_VECTOR_PUT.format(table=self._table(space.id))
        statements: list[Statement] = [
            (
                sql,
                (
                    manifest.manifest_id,
                    e.chunk_id,
                    e.library,
                    json.dumps(list(e.tags)),
                    packed(e.vector),
                ),
            )
            for e in entries
            if e.vector is not None
        ]
        await self._ensure(space)
        try:
            await self.engine.run(statements, atomic=True)
        except StatementError as error:
            if not error.missing_table:
                raise
            self.known.pop(space.id, None)  # dropped by another process since: make it again
            await self._ensure(space)
            await self.engine.run(statements, atomic=True)

    async def remove(
        self, space_id: EmbeddingSpaceId, manifest_id: str, chunk_ids: Collection[ChunkId]
    ) -> None:
        """Delete some entries of a version in a space; an unknown space is a no-op.

        Args:
            space_id: The space.
            manifest_id: The version.
            chunk_ids: The chunks.

        Raises:
            StatementError: A statement failed (a missing table is not an error here).
        """
        ids = sorted(set(chunk_ids))
        if not ids:
            return
        sql = LIBSQL_VECTOR_REMOVE.format(table=self._table(space_id), ids=placeholders(len(ids)))
        try:
            await self.engine.run([(sql, [manifest_id, *ids])], atomic=True)
        except StatementError as error:
            if not error.missing_table:
                raise
            self.known.pop(space_id, None)

    async def delete(self, manifest_ids: Collection[str]) -> None:
        """Delete the versions' entries in every space, in one transaction.

        Args:
            manifest_ids: The versions.

        Raises:
            StatementError: A statement failed (a missing table is not an error here).
        """
        ids = sorted(set(manifest_ids))
        if not ids:
            return
        try:
            await self._delete(ids)
        except StatementError as error:
            if not error.missing_table:
                raise
            await self._delete(ids)  # a space was dropped meanwhile: the registry has moved on

    async def _delete(self, ids: Sequence[str]) -> None:
        """Delete the versions' entries in every space the registry lists now.

        Args:
            ids: The versions.
        """
        (spaces,) = await self.engine.run(
            [(LIBSQL_SPACE_IDS.format(spaces=self._spaces), ())], atomic=False
        )
        marks = placeholders(len(ids))
        await self.engine.run(
            [
                (LIBSQL_VECTOR_DELETE.format(table=self._table(int(s)), ids=marks), ids)
                for (s,) in spaces
            ],
            atomic=True,
        )

    async def held(self, space_id: EmbeddingSpaceId, library: str | None) -> Sequence[HeldVersion]:
        """List the versions the space holds; empty for an unknown space.

        Args:
            space_id: The space.
            library: Only this library's, if given.

        Returns:
            One per version held, by manifest ID.

        Raises:
            StatementError: A statement failed (a missing table is not an error here).
        """
        where, args = ("WHERE library = ?", [library]) if library is not None else ("", [])
        sql = LIBSQL_HELD.format(table=self._table(space_id), where=where)
        try:
            (rows,) = await self.engine.run([(sql, args)], atomic=False)
        except StatementError as error:
            if not error.missing_table:
                raise
            self.known.pop(space_id, None)
            return []
        return held_versions(rows)

    async def nearest(
        self,
        space: EmbeddingSpace,
        manifest_ids: Sequence[str],
        query: Sequence[float],
        tag_filter: TagFilter,
        limit: int,
    ) -> Sequence[BackendNeighbour]:
        """Find the versions' entries nearest to the query, through the vector index.

        The index is shared by every version of the space, so it is asked for enough neighbours
        that the asked versions' share of them fills the limit; those are kept (filtered by
        version and tags in SQL) and ranked by their exact cosine distance. When that share is
        too small for the index to give enough, the asked versions' vectors are scanned exactly.

        Args:
            space: The space.
            manifest_ids: The versions searched.
            query: The query's vector.
            tag_filter: Which chunks may be returned.
            limit: How many hits at most.

        Returns:
            The nearest entries, nearest first; ties by chunk ID, then manifest ID.

        Raises:
            StatementError: A statement failed (a missing table is not an error here).
        """
        ids = list(dict.fromkeys(manifest_ids))
        if not ids or limit <= 0:
            return []
        tags, tag_args = tag_condition(tag_filter)
        names = {"table": self._table(space.id), "ids": placeholders(len(ids)), "tags": tags}
        scoped, everything = (sql.format(**names) for sql in LIBSQL_NEAREST_SIZES)
        try:
            (held,), (top,) = await self.engine.run(
                [(scoped, [*ids, *tag_args]), (everything, ())], atomic=False
            )
        except StatementError as error:
            if not error.missing_table:
                raise
            self.known.pop(space.id, None)
            return []
        count, rows = int(held[0]), int(top[0])
        if not count:
            return []
        blob = packed(query)
        wanted = min(limit, count)
        k = math.ceil(wanted * LIBSQL_ANN_OVERFETCH * rows / count)
        found: list[Row] = []
        if k < min(rows, LIBSQL_ANN_MAX_CANDIDATES):
            sql = LIBSQL_NEAREST_INDEX.format(**names, k=k)
            (found,) = await self.engine.run(
                [(sql, [blob, blob, *ids, *tag_args, limit])], atomic=False
            )
        if len(found) < wanted:  # the index gave too few of theirs: compare all of theirs
            sql = LIBSQL_NEAREST_SCAN.format(**names)
            (found,) = await self.engine.run([(sql, [blob, *ids, *tag_args, limit])], atomic=False)
        return [
            BackendNeighbour(manifest_id=m, chunk_id=ChunkId(c), distance=max(0.0, float(d)))
            for m, c, d in found
        ]
