"""The vector backend: entries written to a space, and the search through its index."""

import json
import math
from collections.abc import Collection, Sequence
from dataclasses import dataclass, field

from exactdocs.retrieval.adapters.driven.libsql_index._engines import (
    Engine,
    Row,
    Statement,
    StatementError,
)
from exactdocs.retrieval.adapters.driven.libsql_index._queries import placeholders, tag_condition
from exactdocs.retrieval.adapters.driven.libsql_index._rows import held_versions, packed
from exactdocs.retrieval.constants._embedded import (
    LIBSQL_ANN_MAX_CANDIDATES,
    LIBSQL_ANN_OVERFETCH,
    LIBSQL_BACKEND,
    LIBSQL_DEFAULT_COMPRESSION,
    LIBSQL_DEFAULT_PREFIX,
    LIBSQL_HELD,
    LIBSQL_NEAREST_INDEX,
    LIBSQL_NEAREST_SCAN,
    LIBSQL_NEAREST_SIZES,
    LIBSQL_SPACE_CREATE,
    LIBSQL_SPACE_DROP,
    LIBSQL_SPACE_IDS,
    LIBSQL_SPACES_TABLE,
    LIBSQL_VECTOR_CHECK,
    LIBSQL_VECTOR_DELETE,
    LIBSQL_VECTOR_PUT,
    LIBSQL_VECTOR_REMOVE,
)
from exactdocs.retrieval.errors import IndexBackendUnavailableError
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
class LibsqlVectorBackend:
    """Implements ``ports.driven.VectorBackend`` with libSQL's native vectors and vector index."""

    engine: Engine = field(repr=False)
    """The server or the local file."""
    prefix: str = LIBSQL_DEFAULT_PREFIX
    """What every table name starts with."""
    compress_neighbors: str = LIBSQL_DEFAULT_COMPRESSION
    """How the vector index stores a neighbour's vector (``float8``, ``float1bit``...)."""
    max_neighbors: int | None = None
    """The most neighbours of a node in the index; ``None``: libSQL's default."""
    name: str = LIBSQL_BACKEND
    """The registered name."""
    known: dict[EmbeddingSpaceId, int] = field(default_factory=dict, repr=False)
    """The spaces this process found or made in the registry, with their dimensions."""

    @property
    def _spaces(self) -> str:
        """The registry of spaces: their IDs and dimensions."""
        return f"{self.prefix}_spaces"

    def _table(self, space_id: EmbeddingSpaceId | int) -> str:
        """Name a space's table.

        Args:
            space_id: The space.

        Returns:
            ``<prefix>_space_<id>``.
        """
        return f"{self.prefix}_space_{int(space_id)}"

    async def open(self) -> None:
        """Connect, check that it has native vectors, and create the registry.

        Raises:
            IndexBackendUnavailableError: It is not libSQL (no ``vector32``).
        """
        await self.engine.open()
        try:
            await self.engine.run([(LIBSQL_VECTOR_CHECK, ())], atomic=False)
        except StatementError as error:
            reason = f"no native vectors here, is it libSQL? ({error.reason})"
            raise IndexBackendUnavailableError(self.name, reason) from None
        await self.engine.run([(LIBSQL_SPACES_TABLE.format(spaces=self._spaces), ())], atomic=True)

    async def close(self) -> None:
        """Release the connection."""
        await self.engine.close()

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

    async def _ensure(self, space: EmbeddingSpace) -> None:
        """Create the space's table and vector index unless they are there with its dimensions.

        Args:
            space: The space.

        Raises:
            IndexBackendUnavailableError: The registry holds the space with other dimensions
                (another ExactDocs instance with the same ``prefix``).
        """
        dimensions = space.spec.dimensions
        if self.known.get(space.id) == dimensions:
            return
        table = self._table(space.id)
        settings = ["'metric=cosine'", f"'compress_neighbors={self.compress_neighbors}'"]
        if self.max_neighbors is not None:
            settings.append(f"'max_neighbors={self.max_neighbors}'")
        names = {
            "spaces": self._spaces,
            "table": table,
            "dimensions": dimensions,
            "settings": ", ".join(settings),
        }
        register, *create, read = (sql.format(**names) for sql in LIBSQL_SPACE_CREATE)
        found = await self.engine.run(
            [
                (register, (int(space.id), dimensions)),
                *((sql, ()) for sql in create),
                (read, (int(space.id),)),
            ],
            atomic=True,
        )
        held = int(found[-1][0][0])
        if held != dimensions:
            reason = (
                f"the table {table} holds vectors of {held} dimensions, not {dimensions}: "
                "another instance uses this prefix"
            )
            raise IndexBackendUnavailableError(self.name, reason)
        self.known[space.id] = dimensions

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

    async def drop_space(self, space_id: EmbeddingSpaceId) -> None:
        """Drop the space's vector index and table, and forget it.

        Args:
            space_id: The space.
        """
        self.known.pop(space_id, None)
        names = {"spaces": self._spaces, "table": self._table(space_id)}
        *drops, forget = (sql.format(**names) for sql in LIBSQL_SPACE_DROP)
        await self.engine.run(
            [*((sql, ()) for sql in drops), (forget, (int(space_id),))], atomic=True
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
