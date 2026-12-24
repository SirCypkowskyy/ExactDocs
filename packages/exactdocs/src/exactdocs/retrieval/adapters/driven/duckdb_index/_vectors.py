"""The vector backend: an exact cosine scan of one table per space."""

from collections.abc import Collection, Sequence
from dataclasses import dataclass

from exactdocs.retrieval.adapters.driven.duckdb_index._database import DuckDBFile
from exactdocs.retrieval.adapters.driven.duckdb_index._queries import (
    Connection,
    held_rows,
    in_transaction,
)
from exactdocs.retrieval.adapters.driven.duckdb_index._schema import (
    no_tables,
    space_table_of,
    space_tables,
)
from exactdocs.retrieval.constants._embedded._duckdb import (
    _DUCKDB_NEAREST,
    _DUCKDB_TAGS,
    _DUCKDB_VECTOR_CREATE,
    _DUCKDB_VECTOR_DELETE_CHUNKS,
    _DUCKDB_VECTOR_DELETE_MANIFESTS,
    _DUCKDB_VECTOR_DROP,
    _DUCKDB_VECTOR_INSERT,
    DUCKDB_BACKEND,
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


@dataclass(slots=True, kw_only=True)  # conventions: allow-mutable-dataclass -- opened at start
class DuckDBVectorBackend:
    """Implements ``ports.driven.VectorBackend`` on a DuckDB file: exact cosine over a column."""

    file: DuckDBFile
    """The database file."""
    name: str = DUCKDB_BACKEND
    """The registered name."""

    async def open(self) -> None:
        """Open the file (each space's table is made at its first put)."""
        await self.file.open(no_tables, fts=False)

    async def close(self) -> None:
        """Close the file."""
        await self.file.close()

    async def put(
        self, space: EmbeddingSpace, manifest: IndexedManifest, entries: Sequence[IndexEntry]
    ) -> None:
        """Add or replace the entries in the space's table (made at its first put).

        Args:
            space: The space.
            manifest: The version.
            entries: Some of its entries, each with a vector.
        """
        kept = [e for e in entries if e.vector is not None]
        if not kept:
            return
        table, dimensions = space_table_of(space.id), int(space.spec.dimensions)
        chunks = [e.chunk_id for e in kept]
        params = {
            "manifest": manifest.manifest_id,
            "library": manifest.library,
            "version": manifest.version_id,
            "chunks": chunks,
            "articles": [e.article_path for e in kept],
            "headings": [list(e.heading_path) for e in kept],
            "tags": [list(e.tags) for e in kept],
            "vectors": [list(e.vector or ()) for e in kept],
        }

        def write(connection: Connection) -> None:
            """Make the table if needed, then replace the rows in one transaction.

            Args:
                connection: The connection.
            """
            connection.execute(_DUCKDB_VECTOR_CREATE.format(table=table, dimensions=dimensions))

            def statements() -> None:
                """The delete and the insert."""
                connection.execute(
                    _DUCKDB_VECTOR_DELETE_CHUNKS.format(table=table),
                    {"manifest": manifest.manifest_id, "chunks": chunks},
                )
                connection.execute(
                    _DUCKDB_VECTOR_INSERT.format(table=table, dimensions=dimensions), params
                )

            in_transaction(connection, statements)

        await self.file.run(write)

    async def remove(
        self, space_id: EmbeddingSpaceId, manifest_id: str, chunk_ids: Collection[ChunkId]
    ) -> None:
        """Delete some entries of a version in a space.

        Args:
            space_id: The space.
            manifest_id: The version.
            chunk_ids: The chunks.
        """
        if not chunk_ids:
            return
        table = space_table_of(space_id)
        params = {"manifest": manifest_id, "chunks": list(chunk_ids)}

        def write(connection: Connection) -> None:
            """Delete the rows, if the space has a table.

            Args:
                connection: The connection.
            """
            if table in space_tables(connection):
                connection.execute(_DUCKDB_VECTOR_DELETE_CHUNKS.format(table=table), params)

        await self.file.run(write)

    async def delete(self, manifest_ids: Collection[str]) -> None:
        """Delete the versions' entries in every space.

        Args:
            manifest_ids: The versions.
        """
        if not manifest_ids:
            return
        params = {"manifests": list(manifest_ids)}

        def write(connection: Connection) -> None:
            """Delete the rows from every space's table, in one transaction.

            Args:
                connection: The connection.
            """

            def statements() -> None:
                """One delete per space."""
                for table in space_tables(connection):
                    connection.execute(_DUCKDB_VECTOR_DELETE_MANIFESTS.format(table=table), params)

            in_transaction(connection, statements)

        await self.file.run(write)

    async def drop_space(self, space_id: EmbeddingSpaceId) -> None:
        """Drop a space's table.

        Args:
            space_id: The space.
        """
        sql = _DUCKDB_VECTOR_DROP.format(table=space_table_of(space_id))
        await self.file.run(lambda connection: connection.execute(sql))

    async def held(self, space_id: EmbeddingSpaceId, library: str | None) -> Sequence[HeldVersion]:
        """List the versions the space holds.

        Args:
            space_id: The space.
            library: Only this library's, if given.

        Returns:
            One per version held; none for an unknown space.
        """
        table = space_table_of(space_id)

        def listed(connection: Connection) -> list[HeldVersion]:
            """List them, if the space has a table.

            Args:
                connection: The connection.

            Returns:
                The versions.
            """
            if table not in space_tables(connection):
                return []
            return held_rows(connection, table, library)

        return await self.file.run(listed)

    async def nearest(
        self,
        space: EmbeddingSpace,
        manifest_ids: Sequence[str],
        query: Sequence[float],
        tag_filter: TagFilter,
        limit: int,
    ) -> Sequence[BackendNeighbour]:
        """Compare the query with every vector of the versions (an exact scan).

        Args:
            space: The space.
            manifest_ids: The versions searched.
            query: The query's vector.
            tag_filter: Which chunks may be returned.
            limit: How many hits at most.

        Returns:
            The nearest entries, nearest first; ties by chunk ID, then manifest ID.
        """
        if not manifest_ids or limit <= 0:
            return []
        table = space_table_of(space.id)
        sql = _DUCKDB_NEAREST.format(
            table=table,
            dimensions=int(space.spec.dimensions),
            tags=_DUCKDB_TAGS[tag_filter.match],
        )
        params = {
            "manifests": list(dict.fromkeys(manifest_ids)),
            "query": [float(v) for v in query],
            "tags": list(tag_filter.tags),
            "limit": limit,
        }

        def found(connection: Connection) -> list[BackendNeighbour]:
            """Scan the space's table, if it has one.

            Args:
                connection: The connection.

            Returns:
                The neighbours.
            """
            if table not in space_tables(connection):
                return []
            return [
                BackendNeighbour(manifest_id=m, chunk_id=ChunkId(c), distance=float(d))
                for m, c, d in connection.execute(sql, params).fetchall()
            ]

        return await self.file.run(found)
