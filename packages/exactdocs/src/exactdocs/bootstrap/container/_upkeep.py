"""The fields of the container, and its nightly upkeep and index check in the background."""

import asyncio
import logging
import threading
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from pathlib import Path

import httpx2
from sqlalchemy.ext.asyncio import AsyncEngine

from exactdocs.bootstrap._wire.ai_startup import LocalRoles
from exactdocs.bootstrap.ai.local import LocalModels
from exactdocs.bootstrap.bridges import IdentityAccessPolicy
from exactdocs.bootstrap.cancellation import being_cancelled
from exactdocs.bootstrap.constants import UPKEEP_RECANCEL_SECONDS, UPKEEP_STOP_SECONDS
from exactdocs.bootstrap.indexes.backends import DriftWatch, IndexBackends
from exactdocs.bootstrap.indexes.search_engine import PostgresSearchChoice
from exactdocs.bootstrap.operations.embedding import requeue_daily
from exactdocs.bootstrap.serving.release_check import ReleaseCheck
from exactdocs.bootstrap.settings import Settings
from exactdocs.catalog import CatalogModule
from exactdocs.catalog.ports.driving import ListLibraries, ListVersions
from exactdocs.identity import IdentityModule
from exactdocs.ingestion import IngestionModule
from exactdocs.ingestion.adapters.driven.github_app import GitHubAppReader
from exactdocs.ingestion.adapters.driving.dbos_worker import DbosJobWorker
from exactdocs.ingestion.adapters.driving.mcp import ResolveHost, resolve_addresses
from exactdocs.ingestion.dtos import QueueEmbeddingCommand
from exactdocs.retrieval import RetrievalModule
from exactdocs.retrieval.ports.driving import SaveProvider, SetLibraryRetrieval
from exactdocs.usage import UsageModule
from exactdocs.usage.dtos import PruneUsageCommand

logger = logging.getLogger(__name__)


def _log_late_failure(task: asyncio.Task[None]) -> None:
    """Read the failure of an upkeep the stop left behind, so it is logged, not left unread.

    Args:
        task: The upkeep, done.
    """
    if not task.cancelled() and (error := task.exception()) is not None:
        logger.warning("the nightly upkeep left behind failed", exc_info=error)


@dataclass(frozen=True, slots=True, kw_only=True)
class ContainerUpkeep:
    """What the container is wired from, and what it does in the background while it runs."""

    settings: Settings
    """The runtime configuration."""
    engine: AsyncEngine
    """The database."""
    catalog: CatalogModule
    """The catalog domain, wired."""
    identity: IdentityModule
    """The identity domain, wired."""
    ingestion: IngestionModule
    """The ingestion domain, wired."""
    retrieval: RetrievalModule
    """The retrieval domain, wired."""
    usage: UsageModule
    """The usage domain (#510): daily counts of reads, searches and answers, wired."""
    job_worker: DbosJobWorker
    """Runs the queued jobs (imports, syncs, embeddings) in ``running(jobs=True)``."""
    list_libraries: ListLibraries
    """Catalog's ``list_libraries`` with the ``ai_enabled`` filter resolved from retrieval and
    ``sync_state`` from ingestion."""
    list_versions: ListVersions
    """Catalog's ``list_versions`` with each version's chunk counts from retrieval (#513)."""
    save_provider: SaveProvider
    """Retrieval's ``save_provider``, then the embedding queued when the embedding role's profile
    changed (REST ``/ai/providers``)."""
    set_library_retrieval: SetLibraryRetrieval
    """Retrieval's ``set_library_retrieval``, then a ``reprocess`` queued when the library's repo
    guidance was turned on (REST ``/libraries/{owner}/{repo}/retrieval``)."""
    access: IdentityAccessPolicy
    """The library roles and the creation permission of the request's caller (the MCP tools
    that add libraries are shown to those who may create them, #613)."""
    work_owner: Path | None = field(default=None, repr=False)
    """On PostgreSQL: this process's own work folder, held (``workdirs.held``) while it runs."""
    search_choice: PostgresSearchChoice | None = field(default=None, repr=False)
    """On PostgreSQL: the search engine, chosen in ``running()`` once the schema is migrated."""
    local: LocalModels = field(repr=False)
    """Runs the ``local`` profiles' models."""
    local_roles: LocalRoles = field(default=(), repr=False)
    """The instance roles on local profiles, loaded at start."""
    sign_in_client: httpx2.AsyncClient | None = field(default=None, repr=False)
    """Calls the identity providers; ``None`` when none is configured. Closed by ``running()``."""
    github_app: GitHubAppReader | None = field(default=None, repr=False)
    """The GitHub App; ``None`` when none is configured. ``running()`` closes its client."""
    index_backends: IndexBackends = field(default_factory=IndexBackends, repr=False)
    """The external search and vector backends (#352), opened in ``running()``."""
    resolve_host: ResolveHost = field(default=resolve_addresses, repr=False)
    """Resolves a host name, for the address check of the MCP tools that add libraries (#613)."""
    drift: DriftWatch | None = field(default=None, repr=False)
    """Compares the external backends with the database while the server runs; ``None`` when
    every index lives in the database."""
    release_check: ReleaseCheck = field(repr=False)
    """Asks for the latest ExactDocs release while the server runs, when it is on (#736)."""
    _run: threading.Lock = field(default_factory=threading.Lock, init=False, repr=False)
    """Held for the duration of ``running()``: a lock, so a run in another thread (a
    TestClient's event loop) is refused as well.
    """

    @asynccontextmanager
    async def _embedding_queued(self) -> AsyncGenerator[None]:
        """Queue the missing embedding in the background while the block runs, and every day.

        A start never waits for the coverage of every version; stopping cancels what is left
        and waits for it at most ``UPKEEP_STOP_SECONDS``, then cancels it again and waits at most
        ``UPKEEP_RECANCEL_SECONDS`` more, then stops without it (logged): its connection may then
        outlive the engine, and a late failure of it is logged, not left unread.
        Then the queueing runs again just after each UTC midnight, when the day's (and on the
        first, the month's) spend windows reset: a version an exhausted budget left unembedded
        (its job stopped with ``ai_budget_reached``) is retried then.

        Yields:
            Nothing: the block runs while the queueing goes on.
        """
        queueing = asyncio.create_task(self._queue_embedding_daily())
        try:
            yield
        finally:
            queueing.cancel()
            # Bounded: an upkeep that does not stop (#308) must not hold the server's stop.
            done, _ = await asyncio.wait({queueing}, timeout=UPKEEP_STOP_SECONDS)
            if not done:
                logger.warning(
                    "the nightly upkeep did not stop within %s s; cancelling it again",
                    UPKEEP_STOP_SECONDS,
                )
                queueing.cancel()  # e.g. it caught the first while releasing its connection
                done, _ = await asyncio.wait({queueing}, timeout=UPKEEP_RECANCEL_SECONDS)
            if not done:
                queueing.add_done_callback(_log_late_failure)
                logger.warning(
                    "the nightly upkeep did not stop after a second cancellation; the server "
                    "stops without it, and its connection may outlive the engine"
                )
            elif not queueing.cancelled() and (error := queueing.exception()) is not None:
                logger.warning("the nightly upkeep failed while it stopped", exc_info=error)

    @asynccontextmanager
    async def _drift_watched(self) -> AsyncGenerator[None]:
        """Compare the external backends with the database in the background while serving.

        Stopping cancels the check and waits for it at most ``UPKEEP_STOP_SECONDS``, so its
        connection is back before the engine is disposed.

        Yields:
            Nothing: the block runs while the checks go on.
        """
        if self.drift is None:
            yield
            return
        watching = asyncio.create_task(self.drift.run())
        try:
            yield
        finally:
            watching.cancel()
            done, _ = await asyncio.wait({watching}, timeout=UPKEEP_STOP_SECONDS)
            if not done:
                watching.add_done_callback(_log_late_failure)
                logger.warning("the external index check did not stop; the server stops without it")

    async def _queue_embedding_daily(self) -> None:
        """Run the nightly upkeep now, then after every UTC midnight (one process does)."""
        await self.nightly()
        await requeue_daily(engine=self.engine, queue=self.nightly)

    async def nightly(self) -> None:
        """Queue the missing embedding, prune HyDE's and the agentic answer cache, then usage.

        Each part is logged on failure and never stops the others or the server. A failure while
        the server stops (it cancels this) is raised instead, so the upkeep ends (#308).
        """
        await self.queue_embedding()
        try:
            await self.retrieval.prune_hypotheses()
        except Exception:
            if being_cancelled():  # the error replaced the server's stop: stop all the same
                raise
            logger.exception("pruning the answer caches failed; it runs again tomorrow")
        try:
            pruned = await self.usage.prune_usage(PruneUsageCommand())
        except Exception:
            if being_cancelled():
                raise
            logger.exception("pruning the usage counts failed; it runs again tomorrow")
        else:
            if pruned.deleted:
                logger.info(
                    "%d usage counters before %s were deleted (retention)",
                    pruned.deleted,
                    pruned.first_kept,
                )

    async def queue_embedding(self) -> None:
        """Queue the embedding of every version the configured model has not embedded.

        A new or changed embedding model, or versions imported while none was configured, are
        embedded in the background from here. No model is called: only the stored spaces are
        read. A failure is logged and never stops the start (BM25 answers meanwhile); one while
        the server stops (it cancels this) is raised instead, so the upkeep ends (#308).
        """
        try:
            queued = await self.ingestion.queue_embedding(QueueEmbeddingCommand())
        except Exception:
            if being_cancelled():  # the error replaced the server's stop: stop all the same
                raise
            logger.exception("could not queue the embedding of the versions not embedded yet")
            return
        if queued.queued:
            logger.info("%d versions are being embedded in the background", queued.queued)
