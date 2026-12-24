"""The embedding spaces: their rows and the ``vector`` table each one has."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import insert, select, update
from sqlalchemy.ext.asyncio import AsyncConnection

from exactdocs.retrieval.adapters.driven.postgres_vectors._extension import PgvectorExtension
from exactdocs.retrieval.adapters.driven.postgres_vectors._queries import for_space
from exactdocs.retrieval.adapters.driven.vector_tables import iso, space_from_row, spaces_table
from exactdocs.retrieval.constants._indexes._vectors import (
    _PG_VECTOR_ANALYZE,
    _PG_VECTOR_CREATE,
    _PG_VECTOR_INLINE,
    _VECTOR_DROP,
)
from exactdocs.retrieval.errors import RetiredEmbeddingSpaceError, UnknownEmbeddingSpaceError
from exactdocs.retrieval.models import EmbeddingSpace, EmbeddingSpaceId, EmbeddingSpec, SpaceState


@dataclass(frozen=True, slots=True, kw_only=True)
class PostgresVectorSpaces(PgvectorExtension):
    """What ``PostgresVectorIndex`` does with the spaces themselves, and how it finds a live one."""

    async def spaces(self) -> Sequence[EmbeddingSpace]:
        """List every space, oldest first.

        Returns:
            The spaces.
        """
        async with self.engine.connect() as connection:
            rows = await connection.execute(select(spaces_table).order_by(spaces_table.c.id))
            return [space_from_row(r) for r in rows]

    async def create_space(self, spec: EmbeddingSpec, at: datetime) -> EmbeddingSpace:
        """Record the space and create its ``vector(<dimensions>)`` table, in one transaction.

        Args:
            spec: The model and format of its vectors.
            at: When it is created.

        Returns:
            The new space.
        """
        schema = await self._schema()
        async with self._write() as connection:
            space_id = await connection.scalar(
                insert(spaces_table)
                .values(
                    profile_kind=spec.profile_kind,
                    model=spec.model,
                    dimensions=spec.dimensions,
                    metric=spec.metric.value,
                    input_format=spec.input_format,
                    state=SpaceState.BUILDING.value,
                    created_at=iso(at),
                )
                .returning(spaces_table.c.id)
            )
            space_id = EmbeddingSpaceId(int(space_id or 0))
            await self._create_table(connection, space_id, int(spec.dimensions), schema)
            row = (
                await connection.execute(select(spaces_table).where(spaces_table.c.id == space_id))
            ).one()
        return space_from_row(row)

    async def create_table(
        self, connection: AsyncConnection, space_id: EmbeddingSpaceId, dimensions: int
    ) -> None:
        """Create the table of a space already in ``retrieval_embedding_spaces``, in ``connection``.

        How a move from SQLite (bootstrap's ``move_to_postgres``, #698) brings a space over: its
        row is copied as it was, then its table is created here as ``create_space`` creates it.
        ``available()`` must have answered ``True`` first.

        Args:
            connection: The caller's transaction.
            space_id: The space.
            dimensions: Its vectors' dimensions.
        """
        await self._create_table(connection, space_id, dimensions, await self._schema())

    async def _create_table(
        self, connection: AsyncConnection, space_id: EmbeddingSpaceId, dimensions: int, schema: str
    ) -> None:
        """Create a space's ``vector(<dimensions>)`` table, its vectors kept in the row.

        Args:
            connection: The transaction.
            space_id: The space.
            dimensions: Its vectors' dimensions.
            schema: pgvector's schema, quoted.
        """
        await connection.exec_driver_sql(
            for_space(_PG_VECTOR_CREATE, space_id, schema=schema, dimensions=dimensions)
        )
        await connection.exec_driver_sql(for_space(_PG_VECTOR_INLINE, space_id))

    async def activate_space(self, space_id: EmbeddingSpaceId, at: datetime) -> EmbeddingSpace:
        """Mark the space active, keeping the time of its first activation.

        Args:
            space_id: The space.
            at: When it became active.

        Returns:
            The space now.
        """
        async with self._write() as connection:
            space = await self._live(connection, space_id)
            await connection.execute(
                update(spaces_table)
                .where(spaces_table.c.id == space_id)
                .values(
                    state=SpaceState.ACTIVE.value,
                    activated_at=iso(space.activated_at or at),
                )
            )
            # It was just filled: searches must not wait for autovacuum to get good plans.
            await connection.exec_driver_sql(for_space(_PG_VECTOR_ANALYZE, space_id))
            row = (
                await connection.execute(select(spaces_table).where(spaces_table.c.id == space_id))
            ).one()
        return space_from_row(row)

    async def retire_space(self, space_id: EmbeddingSpaceId) -> None:
        """Mark the space retired and drop its table, in one transaction.

        Args:
            space_id: The space.
        """
        async with self._write() as connection:
            await self._find(connection, space_id)
            await connection.execute(
                update(spaces_table)
                .where(spaces_table.c.id == space_id)
                .values(state=SpaceState.RETIRED.value)
            )
            await connection.exec_driver_sql(for_space(_VECTOR_DROP, space_id))

    async def _find(
        self, connection: AsyncConnection, space_id: EmbeddingSpaceId
    ) -> EmbeddingSpace:
        """Read a space.

        Args:
            connection: The connection to read with.
            space_id: The space.

        Returns:
            It, in any state.

        Raises:
            UnknownEmbeddingSpaceError: No space has this ID.
        """
        row = (
            await connection.execute(select(spaces_table).where(spaces_table.c.id == space_id))
        ).one_or_none()
        if row is None:
            raise UnknownEmbeddingSpaceError(space_id)
        return space_from_row(row)

    async def _live(
        self, connection: AsyncConnection, space_id: EmbeddingSpaceId
    ) -> EmbeddingSpace:
        """Read a space that is not retired.

        Args:
            connection: The connection to read with.
            space_id: The space.

        Returns:
            It.

        Raises:
            RetiredEmbeddingSpaceError: It was retired.
        """
        space = await self._find(connection, space_id)
        if space.state is SpaceState.RETIRED:
            raise RetiredEmbeddingSpaceError(space_id)
        return space
