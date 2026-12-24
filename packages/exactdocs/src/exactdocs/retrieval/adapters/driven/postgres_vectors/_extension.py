"""Finding pgvector's extension in the database, or creating it."""

import logging
from collections.abc import Callable
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import Row, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine
from sqlalchemy.types import TypeEngine

from exactdocs.retrieval.adapters.driven.postgres_vectors._errors import first_line, transient
from exactdocs.retrieval.adapters.driven.postgres_vectors._pgvector import pgvector_type
from exactdocs.retrieval.constants._indexes._vectors import (
    _PG_EXTENSION_CREATE,
    _PG_EXTENSION_SCHEMA,
    _PG_EXTENSIONS_SCHEMA_WRITABLE,
    _PG_READ_ONLY,
    EXTENSIONS_SCHEMA,
)
from exactdocs.retrieval.errors import VectorStoreUnavailableError
from exactdocs.retrieval.kinds import VectorStoreRequirement

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True, kw_only=True)
class PgvectorExtension:
    """Where ``PostgresVectorIndex`` finds pgvector's extension, or why it cannot be had."""

    engine: AsyncEngine
    """The application database (PostgreSQL)."""
    extension: str = VectorStoreRequirement.PGVECTOR
    """The extension's name (tests: one that is not installed)."""
    vector_type: Callable[[], TypeEngine[Any]] = pgvector_type
    """Returns pgvector's SQLAlchemy type (raises ``ImportError`` without the ``[ai]`` extra)."""
    _found: dict[str, str] = field(default_factory=dict)
    """``schema``: where the extension is, once found; ``missing``: why it cannot be had."""

    def _write(self) -> AbstractAsyncContextManager[AsyncConnection]:
        """Open a write transaction that takes its turn with the others (``begin_immediate``).

        Returns:
            The transaction's connection, as a context manager.
        """
        return self.engine.execution_options(begin_immediate=True).begin()

    async def _schema(self) -> str:
        """Find the schema of pgvector's extension, creating the extension if it is not there.

        A plain read first (no write turn): once the extension is there, that is all it takes,
        and the answer is kept for the life of the process. Only when it is missing, and this
        process may write, it takes the write turn (two processes never create it together)
        and creates it. What cannot change by itself (the role may not create it, the server
        does not have pgvector) is kept too; a read-only process (``serve --stdio``), a busy
        write turn or an unreachable database is asked again next time. The schema is quoted,
        ready for SQL.

        Returns:
            The quoted schema, e.g. ``public``.

        Raises:
            VectorStoreUnavailableError: The ``[ai]`` extra is missing, or the extension is not
                in the database and cannot be created here (now).
        """
        if "schema" in self._found:
            return self._found["schema"]
        if "missing" in self._found:
            raise VectorStoreUnavailableError(self._found["missing"])
        try:
            self.vector_type()
        except ImportError as exc:
            self._found["missing"] = "pgvector's Python package (the [ai] extra) is not installed"
            raise VectorStoreUnavailableError(self._found["missing"]) from exc
        schema, read_only = await self._look()
        if schema is None and read_only:
            reason = (
                f'the PostgreSQL extension "{self.extension}" (pgvector) is not created yet in '
                "this database, and this process only reads: waiting for the ExactDocs server to "
                f"create it (or a superuser: CREATE EXTENSION {self.extension}; on Supabase, "
                f"CREATE EXTENSION {self.extension} WITH SCHEMA {EXTENSIONS_SCHEMA}, as postgres)"
            )
            raise VectorStoreUnavailableError(reason)
        if schema is None:
            schema = await self._create()
        self._found["schema"] = schema
        return schema

    def _check_usable(self, found: Row[Any] | None) -> str | None:
        """Return the quoted schema of the extension, or ``None`` when it is not there.

        Args:
            found: The extension's schema row (``_PG_EXTENSION_SCHEMA``), if any.

        Returns:
            The schema, quoted for SQL.

        Raises:
            VectorStoreUnavailableError: This role may not use that schema (kept).
        """
        if found is None:
            return None
        if not found.usable:
            reason = (
                f'the PostgreSQL extension "{self.extension}" (pgvector) is in schema '
                f'"{found.schema}", which this role may not use: run GRANT USAGE ON SCHEMA '
                f"{self._quote(str(found.schema))} TO {self._quote(str(found.role))} (then "
                "restart ExactDocs); until then hybrid search answers with BM25"
            )
            self._found["missing"] = reason
            logger.warning("vector search is off: %s", reason)
            raise VectorStoreUnavailableError(reason)
        return self._quote(str(found.schema))

    async def _look(self) -> tuple[str | None, bool]:
        """Read where the extension is, and whether this process's transactions are read-only.

        Returns:
            The quoted schema (``None`` when the extension is not in the database), and whether
            this process may not write.

        Raises:
            VectorStoreUnavailableError: The database did not answer (not kept).
        """
        try:
            async with self.engine.connect() as connection:
                found = (
                    await connection.execute(text(_PG_EXTENSION_SCHEMA), {"name": self.extension})
                ).first()
                read_only = await connection.scalar(text(_PG_READ_ONLY))
        except DBAPIError as exc:
            reason = f"the database did not answer: {first_line(exc)}"
            raise VectorStoreUnavailableError(reason) from exc
        return self._check_usable(found), read_only == "on"

    async def _create(self) -> str:
        """Create the extension in a write turn (it may have been created meanwhile).

        Returns:
            The quoted schema it is in.

        Raises:
            VectorStoreUnavailableError: It cannot be created; kept unless it may pass.
        """
        try:
            async with self._write() as connection:
                return await self._install(connection)
        except DBAPIError as exc:
            reason = (
                f'the PostgreSQL extension "{self.extension}" (pgvector) is not in this database '
                f"and could not be created: {first_line(exc)}. "
                f"A superuser can run CREATE EXTENSION {self.extension} in this database (on "
                f"Supabase, CREATE EXTENSION {self.extension} WITH SCHEMA {EXTENSIONS_SCHEMA}, as "
                "postgres), then restart ExactDocs; until then hybrid search answers with BM25"
            )
            if not transient(exc):
                self._found["missing"] = reason
                logger.warning("vector search is off: %s", reason)
            raise VectorStoreUnavailableError(reason) from exc
        except RuntimeError as exc:
            # The write turn timed out (bootstrap's WriteTurnTimeoutError, which a domain
            # adapter cannot import): another process writes for long; ask again next time.
            reason = f"the extension could not be created now: {exc}"
            raise VectorStoreUnavailableError(reason) from exc

    async def _install(self, connection: AsyncConnection) -> str:
        """Find the extension's schema; create the extension first when it is not there.

        Args:
            connection: A write turn's connection.

        Returns:
            The schema, quoted.

        Raises:
            VectorStoreUnavailableError: The extension is still not there once created.
        """
        name = {"name": self.extension}
        found = (await connection.execute(text(_PG_EXTENSION_SCHEMA), name)).first()
        if found is None:
            into = await connection.scalar(
                text(_PG_EXTENSIONS_SCHEMA_WRITABLE), {"schema": EXTENSIONS_SCHEMA}
            )
            schema = f" WITH SCHEMA {self._quote(EXTENSIONS_SCHEMA)}" if into else ""
            await connection.exec_driver_sql(
                _PG_EXTENSION_CREATE.format(extension=self._quote(self.extension), schema=schema)
            )
            found = (await connection.execute(text(_PG_EXTENSION_SCHEMA), name)).first()
            logger.info("created the PostgreSQL extension %s for vector search", self.extension)
        schema = self._check_usable(found)
        if schema is None:  # CREATE EXTENSION IF NOT EXISTS succeeded: it is there
            reason = f'the PostgreSQL extension "{self.extension}" was not found once created'
            raise VectorStoreUnavailableError(reason)
        return schema

    def _quote(self, name: str) -> str:
        """Quote an identifier for SQL.

        Args:
            name: A schema or extension name.

        Returns:
            It, quoted where PostgreSQL needs it.
        """
        return self.engine.dialect.identifier_preparer.quote(name)
