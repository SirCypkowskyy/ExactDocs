"""The embedding spaces: their rows and the vector table each one has."""

from collections.abc import Sequence
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import insert, select, update
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from exactdocs.retrieval.adapters.driven.sqlite_vectors._queries import for_space
from exactdocs.retrieval.adapters.driven.vector_tables import iso, space_from_row, spaces_table
from exactdocs.retrieval.constants._indexes._vectors import _VECTOR_CREATE, _VECTOR_DROP
from exactdocs.retrieval.errors import RetiredEmbeddingSpaceError, UnknownEmbeddingSpaceError
from exactdocs.retrieval.models import EmbeddingSpace, EmbeddingSpaceId, EmbeddingSpec, SpaceState


@dataclass(frozen=True, slots=True, kw_only=True)
class SqliteVectorSpaces:
    """What ``SqliteVectorIndex`` does with the spaces themselves, and how it finds a live one."""

    engine: AsyncEngine
    """The application database."""

    async def spaces(self) -> Sequence[EmbeddingSpace]:
        """List every space, oldest first.

        Returns:
            The spaces.
        """
        async with self.engine.connect() as connection:
            rows = await connection.execute(select(spaces_table).order_by(spaces_table.c.id))
            return [space_from_row(r) for r in rows]

    async def create_space(self, spec: EmbeddingSpec, at: datetime) -> EmbeddingSpace:
        """Record the space and create its table, in one transaction.

        Args:
            spec: The model and format of its vectors.
            at: When it is created.

        Returns:
            The new space.
        """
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
            await connection.exec_driver_sql(
                for_space(_VECTOR_CREATE, space_id, size=4 * spec.dimensions)
            )
            row = (
                await connection.execute(select(spaces_table).where(spaces_table.c.id == space_id))
            ).one()
        return space_from_row(row)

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

    def _write(self) -> AbstractAsyncContextManager[AsyncConnection]:
        """Open a write transaction (BEGIN IMMEDIATE, as the other repositories do).

        Returns:
            The transaction's connection, as a context manager.
        """
        return self.engine.execution_options(begin_immediate=True).begin()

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
