"""The container of a read-only process."""

import threading
from collections.abc import AsyncGenerator
from contextlib import ExitStack, asynccontextmanager
from dataclasses import dataclass, field
from typing import Self

from sqlalchemy.ext.asyncio import AsyncEngine

from exactdocs.bootstrap._wire.ai_startup import LocalRoles, warm_ai
from exactdocs.bootstrap._wire.read_side import ReadSide
from exactdocs.bootstrap.access.unrestricted import UnrestrictedAccess
from exactdocs.bootstrap.ai.local import LocalModels
from exactdocs.bootstrap.indexes.backends import IndexBackends, build_index_backends
from exactdocs.bootstrap.indexes.search_engine import PostgresSearchChoice
from exactdocs.bootstrap.settings import Settings
from exactdocs.bootstrap.storage.database import (
    check_schema_is_current,
    open_database,
    open_spend_ledger_database,
)
from exactdocs.bootstrap.storage.instance_lock import using_instance
from exactdocs.catalog import CatalogModule
from exactdocs.retrieval import RetrievalModule


@dataclass(frozen=True, slots=True, kw_only=True)
class ReadOnlyContainer:
    """Catalog and retrieval over an existing database opened read-only (``serve --stdio``).

    No identity, ingestion, worker, secret key, ``known_hosts`` or ``git``: nothing here can write
    but the AI spend ledger, over its own engine (#274).
    """

    settings: Settings
    """The runtime configuration (which AI roles to load the SDKs for at start)."""
    engine: AsyncEngine
    """The database, opened read-only."""
    spend_engine: AsyncEngine = field(repr=False)
    """Writes the AI spend ledger and nothing else (``open_spend_ledger_database``)."""
    catalog: CatalogModule
    """The catalog domain, wired."""
    retrieval: RetrievalModule
    """The retrieval domain, wired."""
    search_choice: PostgresSearchChoice | None = field(default=None, repr=False)
    """On PostgreSQL: the search engine, chosen in ``running()``."""
    local: LocalModels = field(repr=False)
    """Runs the ``local`` profiles' models."""
    local_roles: LocalRoles = field(default=(), repr=False)
    """The instance roles on local profiles, loaded at start."""
    index_backends: IndexBackends = field(default_factory=IndexBackends, repr=False)
    """The external search and vector backends, opened in ``running()``."""
    _run: threading.Lock = field(default_factory=threading.Lock, init=False, repr=False)
    """Held for the duration of ``running()``, which runs once at a time."""

    @classmethod
    def build(cls, settings: Settings) -> Self:
        """Open the database read-only; ``StartupError`` when it does not exist.

        Args:
            settings: The runtime configuration.

        Returns:
            The container, not running yet.
        """
        backends = build_index_backends(settings)  # an unusable one stops here, before the files
        engine = open_database(settings, read_only=True)
        spend_engine = open_spend_ledger_database(settings)
        read = ReadSide.build(
            engine,
            settings,
            access=UnrestrictedAccess(),
            read_only=True,
            spend_engine=spend_engine,
            index_backends=backends,
        )
        return cls(
            settings=settings,
            engine=engine,
            spend_engine=spend_engine,
            catalog=read.catalog,
            retrieval=read.retrieval,
            search_choice=read.search_choice,
            local=read.local,
            local_roles=read.local_roles,
            index_backends=backends,
        )

    @asynccontextmanager
    async def running(self) -> AsyncGenerator[None]:
        """Check the schema is current (no migration), serve, then release the connections.

        Runs once at a time, like ``Container.running()``: ``RuntimeError`` otherwise.

        Yields:
            Control while the container serves.

        Raises:
            RuntimeError: The container is already running.
        """
        if not self._run.acquire(blocking=False):
            message = "this container is already running; run it once"
            raise RuntimeError(message)
        instance = ExitStack()
        try:
            # It writes AI spend: a move to PostgreSQL must not copy while it runs (#698).
            instance.enter_context(using_instance(self.engine, required=False))
            await check_schema_is_current(self.engine)
            if self.search_choice is not None:  # it may not make the BM25 index: it only reads
                await self.search_choice.choose(create=False)
            await self.index_backends.open()
            await warm_ai(self.retrieval, self.local, self.local_roles)
            yield
        finally:
            try:
                self.local.close()  # queued local model calls are dropped, not waited for
                await self.index_backends.close()
                try:
                    await self.engine.dispose()
                finally:
                    await self.spend_engine.dispose()
            finally:
                instance.close()
                self._run.release()
