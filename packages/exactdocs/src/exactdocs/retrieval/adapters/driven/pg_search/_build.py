"""Building the BM25 index once, however many processes start together."""

import asyncio
from dataclasses import dataclass

from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine

from exactdocs.retrieval.adapters.driven.pg_search._missing import Bm25Missing
from exactdocs.retrieval.constants._indexes._postgres import (
    _PG_BM25_INDEX,
    _PG_BM25_INDEXES,
    _PG_BM25_LOCK,
    _PG_EXTENSION,
    PG_BM25_POLL_SECONDS,
    PG_SEARCH_EXTENSION,
)


@dataclass(frozen=True, slots=True, kw_only=True)
class Bm25Build:
    """How ``PgSearchIndex`` gets its BM25 index, and the lock its builds take turns with."""

    engine: AsyncEngine
    """The PostgreSQL database."""

    async def prepare(self, *, create: bool) -> Bm25Missing | None:
        """Make sure a valid BM25 index exists, or say why `pg_search` cannot answer here.

        The index is built ``CONCURRENTLY``, so imports and other writers go on meanwhile (a first
        start on a large index takes a while). Processes that start together take turns through
        a session advisory lock, so it is built once; a build a crash left invalid is dropped and
        built again.

        Args:
            create: Build the index when it is missing (``False``: a read-only process).

        Returns:
            ``None`` when the index answers, else why not.
        """
        async with self.engine.connect() as connection:
            found = (
                await connection.execute(text(_PG_EXTENSION), {"extension": PG_SEARCH_EXTENSION})
            ).one()
            if not found.installed:
                return (
                    Bm25Missing(
                        reason=f"the {PG_SEARCH_EXTENSION} extension is available but not "
                        f"installed in this database (CREATE EXTENSION {PG_SEARCH_EXTENSION} "
                        "CASCADE adds it)",
                        misconfigured=True,
                    )
                    if found.available
                    else Bm25Missing(
                        reason=f"this PostgreSQL server has no {PG_SEARCH_EXTENSION} extension",
                        misconfigured=False,
                    )
                )
            if await self._valid_index(connection):
                return None
            if not create:
                return Bm25Missing(
                    reason="the BM25 index is missing and this read-only process may not build it",
                    misconfigured=True,
                )
            return await self._build_once(connection)

    async def _build_once(self, connection: AsyncConnection) -> Bm25Missing | None:
        """Build the BM25 index unless another process does, or did meanwhile.

        A build that fails (a deadlock, a cancel, a full disk) does not stop the process: what it
        left is dropped and the caller falls back to full-text search over the same rows; the next
        start tries again.

        Args:
            connection: A connection of its own; its open transaction is ended first.

        Returns:
            ``None`` when a valid index exists, else why not.
        """
        await connection.commit()  # the checks above opened a transaction
        autocommit = await connection.execution_options(isolation_level="AUTOCOMMIT")
        if not await self._take_turn(autocommit, until_built=True):
            return None  # another process built it
        try:
            indexes = (await autocommit.execute(text(_PG_BM25_INDEXES))).all()
            if any(index.valid for index in indexes):
                return None
            await self._drop_invalid(autocommit)  # left by a build that died
            try:
                await autocommit.exec_driver_sql(_PG_BM25_INDEX)
            except DBAPIError as error:
                await self._drop_invalid(autocommit)
                return Bm25Missing(
                    reason=f"building the BM25 index failed ({type(error.orig).__name__}: "
                    f"{str(error.orig).strip()}); the next start tries again",
                    misconfigured=True,
                )
        finally:
            await autocommit.execute(
                text("SELECT pg_advisory_unlock(:key)"), {"key": _PG_BM25_LOCK}
            )
        return None

    async def _take_turn(self, autocommit: AsyncConnection, *, until_built: bool) -> bool:
        """Take ``_PG_BM25_LOCK`` for this session: the BM25 index's builds take turns.

        Polled with ``pg_try_advisory_lock``: a statement waiting for the lock would hold a
        snapshot that a ``CREATE INDEX CONCURRENTLY`` in the holder waits for.

        Args:
            autocommit: A connection in autocommit mode; the lock is held by its session.
            until_built: Stop waiting, without the lock, once a valid index exists.

        Returns:
            Whether the lock was taken (the caller releases it).
        """
        while not await autocommit.scalar(
            text("SELECT pg_try_advisory_lock(:key)"), {"key": _PG_BM25_LOCK}
        ):
            if until_built and await self._valid_index(autocommit):
                return False
            await asyncio.sleep(PG_BM25_POLL_SECONDS)
        return True

    @staticmethod
    async def _drop_invalid(autocommit: AsyncConnection) -> None:
        """Drop the invalid BM25 indexes a ``CONCURRENTLY`` build left behind.

        Args:
            autocommit: A connection in autocommit mode.
        """
        for index in (await autocommit.execute(text(_PG_BM25_INDEXES))).all():
            if not index.valid:
                await autocommit.exec_driver_sql(
                    f'DROP INDEX CONCURRENTLY IF EXISTS "{index.name}"'
                )

    @staticmethod
    async def _valid_index(connection: AsyncConnection) -> bool:
        """Tell whether `retrieval_search` has a valid BM25 index.

        Args:
            connection: Any connection to the database.

        Returns:
            Whether one of its BM25 indexes is valid.
        """
        return any(index.valid for index in await connection.execute(text(_PG_BM25_INDEXES)))
