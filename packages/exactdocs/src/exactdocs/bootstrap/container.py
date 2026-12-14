import asyncio
import logging
import threading
from collections.abc import AsyncGenerator, Callable, Mapping
from contextlib import ExitStack, asynccontextmanager, nullcontext
from dataclasses import dataclass, field
from pathlib import Path
from typing import Self

import httpx2
from sqlalchemy.ext.asyncio import AsyncEngine

from exactdocs.bootstrap._network import outbound_network, release_check
from exactdocs.bootstrap.access.sign_in import SignInStandIns, revalidating
from exactdocs.bootstrap.access.unrestricted import UnrestrictedAccess
from exactdocs.bootstrap.ai.local import LocalModels
from exactdocs.bootstrap.ai.startup import LocalRoles, warm_ai
from exactdocs.bootstrap.bridges import IdentityAccessPolicy
from exactdocs.bootstrap.cancellation import being_cancelled
from exactdocs.bootstrap.constants import (
    KNOWN_HOSTS_FILE,
    UPKEEP_RECANCEL_SECONDS,
    UPKEEP_STOP_SECONDS,
    USAGE_FLUSH_SECONDS,
    WORK_DIR,
)
from exactdocs.bootstrap.errors import StartupError
from exactdocs.bootstrap.indexes.backends import DriftWatch, IndexBackends, build_index_backends
from exactdocs.bootstrap.indexes.search_engine import PostgresSearchChoice
from exactdocs.bootstrap.network.outbound import describe as describe_outbound
from exactdocs.bootstrap.operations.embedding import requeue_daily
from exactdocs.bootstrap.operations.library import LibraryOperations
from exactdocs.bootstrap.serving.release_check import ReleaseCheck, checking
from exactdocs.bootstrap.serving.usage_meter import flushing
from exactdocs.bootstrap.settings import Settings
from exactdocs.bootstrap.storage.database import (
    check_schema_is_current,
    is_postgres,
    migrate,
    open_database,
    open_spend_ledger_database,
    warn_unless_session,
)
from exactdocs.bootstrap.storage.instance_lock import using_instance
from exactdocs.bootstrap.storage.workdirs import held, new_work_root, sweep_abandoned_work
from exactdocs.bootstrap.wiring.identity import build_identity, build_usage
from exactdocs.bootstrap.wiring.ingestion import build_ingestion, credential_vault
from exactdocs.bootstrap.wiring.read_side import ReadSide
from exactdocs.bootstrap.wiring.worker import build_worker
from exactdocs.catalog import CatalogModule
from exactdocs.catalog.ports.driving import ListLibraries, ListVersions
from exactdocs.identity import IdentityModule
from exactdocs.ingestion import IngestionModule
from exactdocs.ingestion.adapters.driven.git_cli import GitCli, MissingGit, sweep_stale_fetches
from exactdocs.ingestion.adapters.driven.known_hosts import seed_known_hosts
from exactdocs.ingestion.adapters.driving.dbos_worker import DbosJobWorker
from exactdocs.ingestion.adapters.driving.mcp import ResolveHost, resolve_addresses
from exactdocs.ingestion.dtos import QueueEmbeddingCommand
from exactdocs.ingestion.errors import GitNotInstalledError
from exactdocs.ingestion.ports.driven import (
    Chunker,
    GitGateway,
    GitRemote,
    RenameSource,
    RepositoryFiles,
    RepositoryTree,
)
from exactdocs.retrieval import RetrievalModule
from exactdocs.retrieval.models import RetrievalMode
from exactdocs.retrieval.ports.driven import (
    AgentReads,
    EmbeddingModels,
    ModelFactory,
    ModelRoles,
    RetrievalPipeline,
)
from exactdocs.retrieval.ports.driving import SaveProvider, SetLibraryRetrieval
from exactdocs.usage import UsageModule
from exactdocs.usage.dtos import PruneUsageCommand
from exactdocs_kernel import Clock

logger = logging.getLogger(__name__)


def _log_outbound(settings: Settings) -> None:
    """Say at start how outbound connections leave, when a proxy or a CA bundle is configured.

    Args:
        settings: The runtime configuration.
    """
    network = outbound_network(settings)
    if network.proxied or network.ca_bundle is not None:
        logger.info("Outbound connections (#538): %s", describe_outbound(network))


def _log_late_failure(task: asyncio.Task[None]) -> None:
    """Read the failure of an upkeep the stop left behind, so it is logged, not left unread.

    Args:
        task: The upkeep, done.
    """
    if not task.cancelled() and (error := task.exception()) is not None:
        logger.warning("the nightly upkeep left behind failed", exc_info=error)


def _system_git(settings: Settings, engine: AsyncEngine) -> tuple[GitCli | MissingGit, Path | None]:
    """Return the system ``git`` (or ``MissingGit``, logged) and this process's work folder.

    On SQLite fetches work in ``<data dir>/work``; on PostgreSQL, where processes may share the
    data directory, in a folder of this process's own (``workdirs.py``).

    Args:
        settings: The instance's settings.
        engine: The app's database.

    Returns:
        The git adapter, and on PostgreSQL the work folder ``running()`` holds (else ``None``).
    """
    work_root, owner = settings.data_dir / WORK_DIR, None
    if is_postgres(engine):
        work_root = owner = new_work_root(work_root)
    try:
        seed_known_hosts(settings.data_dir / KNOWN_HOSTS_FILE)
        git: GitCli | MissingGit = GitCli.locate(
            work_root=work_root,
            known_hosts=settings.data_dir / KNOWN_HOSTS_FILE,
            network=outbound_network(settings),  # git's proxy, NO_PROXY and CA bundle (#538)
            max_tree_listing_bytes=settings.max_tree_listing_bytes,
            max_fetch_files=settings.max_fetch_files,
            max_fetch_bytes=settings.max_fetch_bytes,
        )
    except GitNotInstalledError as exc:
        logger.warning("%s", exc)
        git = MissingGit()
    return git, owner


def _with_system_git(
    settings: Settings,
    engine: AsyncEngine,
    remote: GitRemote | None,
    gateway: GitGateway | None,
    renames: RenameSource | None,
    tree: RepositoryTree | None,
    files: RepositoryFiles | None,
) -> tuple[
    GitRemote, GitGateway, RenameSource | None, RepositoryTree, RepositoryFiles, Path | None
]:
    """Fill in the git adapters a caller did not hand in with the system ``git``.

    Args:
        settings: The instance's settings.
        engine: The app's database.
        remote: Lists refs, if given.
        gateway: Fetches repositories, if given (then renames are only detected when
            ``renames`` is given too).
        renames: Detects renamed articles, if given.
        tree: Reads one commit's tree, if given.
        files: Reads instruction files, if given.

    Returns:
        The adapters, then the work folder ``running()`` holds on PostgreSQL (else ``None``).
    """
    git, work_owner = _system_git(settings, engine)
    return (
        remote or git,
        gateway or git,
        renames or (git if gateway is None else None),
        tree or git,
        files or git,
        work_owner,
    )


def _require_shared_key(settings: Settings, engine: AsyncEngine) -> None:
    """Refuse PostgreSQL without ``EXACTDOCS_SECRET_KEY``.

    Each process would otherwise generate its own ``secret.key``, and credentials one sealed
    could not be opened by the others.

    Args:
        settings: The instance's settings.
        engine: The app's database.

    Raises:
        StartupError: On PostgreSQL without a configured key.
    """
    if is_postgres(engine) and settings.secret_key is None:
        message = (
            "On PostgreSQL every ExactDocs process must seal private repositories' "
            "credentials with the same key: set EXACTDOCS_SECRET_KEY (at least 32 random "
            "characters, e.g. `openssl rand -base64 32`) for all of them."
        )
        raise StartupError(message)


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


@dataclass(frozen=True, slots=True, kw_only=True)
class Container:
    """Every domain module, wired. Built once per process."""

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

    @classmethod
    def build(
        cls,
        settings: Settings,
        *,
        remote: GitRemote | None = None,
        gateway: GitGateway | None = None,
        renames: RenameSource | None = None,
        tree: RepositoryTree | None = None,
        files: RepositoryFiles | None = None,
        chunker: Chunker | None = None,
        model_roles: ModelRoles | None = None,
        pipelines: Mapping[RetrievalMode, RetrievalPipeline] | None = None,
        vector_extension: Callable[[], str] | None = None,
        model_factory: ModelFactory | None = None,
        embedding_models: EmbeddingModels | None = None,
        clock: Clock | None = None,
        agent_reads: AgentReads | None = None,
        sign_in: SignInStandIns | None = None,
        index_backends: IndexBackends | None = None,
        resolve_host: ResolveHost | None = None,
    ) -> Self:
        """Choose driven adapters and connect domains through bridges.

        Creates the data directory (``StartupError`` when it is unusable) but opens no
        connection; ``running()`` migrates the schema and releases the engine afterwards.
        An invalid AI configuration (or one this installation cannot call) is a
        ``StartupError``. A missing ``git`` is logged here and reported as
        ``git_not_installed`` by everything that needs it, so the rest still runs. Every
        argument but ``settings`` replaces a production adapter, for tests and the eval suite.

        Args:
            settings: The runtime configuration.
            remote: Lists a repository's refs instead of the system ``git``.
            gateway: Fetches repositories instead of the system ``git``; it detects no renames
                unless ``renames`` is given too.
            renames: Detects renamed articles instead of the system ``git``.
            tree: Looks at one commit's tree without a checkout (previews) instead of the system
                ``git``.
            files: Reads instruction files instead of the system ``git``.
            chunker: Replaces the Markdown chunker.
            model_roles: Stands in for the role resolution over the configured AI profiles.
            pipelines: Stand in for the AI retrieval modes.
            vector_extension: Finds sqlite-vec's extension (tests: one that cannot load).
            model_factory: Replaces pydantic-ai's model construction.
            embedding_models: Replace pydantic-ai's embedding models (the eval suite: an
                in-process one).
            clock: Decides retrieval's spend windows.
            agent_reads: Records the agentic explorer's reads (the eval suite's trace check).
            sign_in: Replace the identity domain's time and the identity providers' network.
            index_backends: Replace the external backends the settings name (tests: several
                containers sharing one in-memory backend).
            resolve_host: Replaces the system resolver of the MCP import address check.

        Returns:
            The container, not running yet.
        """
        outbound_network(settings)  # an unusable proxy or CA bundle stops the start here
        engine = open_database(settings)  # creates the data dir first (or says why not)
        _require_shared_key(settings, engine)
        work_owner = None
        if remote is None or gateway is None or tree is None:
            # The system `git` stands in for every git adapter a test did not hand in.
            remote, gateway, renames, tree, files, work_owner = _with_system_git(
                settings, engine, remote, gateway, renames, tree, files
            )
        vault = credential_vault(settings, engine)
        identity = build_identity(settings, engine, sign_in or SignInStandIns())
        read = ReadSide.build(
            engine,
            settings,
            access=identity.access,
            searchers=identity.searchers,
            model_roles=model_roles,
            pipelines=pipelines,
            vector_extension=vector_extension,
            model_factory=model_factory,
            embedding_models=embedding_models,
            clock=clock,
            agent_reads=agent_reads,
            index_backends=index_backends,
        )
        ingestion = build_ingestion(
            settings,
            engine,
            catalog=read.catalog,
            retrieval=read.retrieval,
            vault=vault,
            access=identity.access,
            remote=remote,
            gateway=gateway,
            tree=tree,
            chunker=chunker,
            renames=renames,
            files=files,
        )
        operations = LibraryOperations.build(
            engine, catalog=read.catalog, retrieval=read.retrieval, ingestion=ingestion
        )
        return cls(
            settings=settings,
            engine=engine,
            access=identity.access,
            resolve_host=resolve_host or resolve_addresses,
            work_owner=work_owner,
            sign_in_client=identity.client,
            index_backends=read.index_backends,
            release_check=release_check(settings, engine),
            drift=DriftWatch(check=read.retrieval.check_external_indexes)
            if read.index_backends.search is not None or read.index_backends.vectors is not None
            else None,
            search_choice=read.search_choice,
            local=read.local,
            local_roles=read.local_roles,
            catalog=read.catalog,
            identity=identity.module,
            ingestion=ingestion,
            retrieval=read.retrieval,
            usage=build_usage(settings, engine, identity, clock),
            list_libraries=operations.list_libraries,
            list_versions=operations.list_versions,
            save_provider=operations.save_provider,
            set_library_retrieval=operations.set_library_retrieval,
            job_worker=build_worker(settings, engine, ingestion),
        )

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

    @asynccontextmanager
    async def running(self, *, jobs: bool = True) -> AsyncGenerator[None]:
        """Migrate the database, serve, then release the connections.

        ``jobs`` also runs the job worker (and the recovery before it). Only the HTTP server
        does: on SQLite one process runs jobs; on PostgreSQL every server process does.

        A container runs once at a time: a second run would share the engine, and whichever
        stopped first would dispose it under the other, stranding the connections the other had
        checked out (a job worker's poll). ``RuntimeError`` refuses it; the app's lifespan is
        such a run, so a container whose app is served is not run on its own as well.

        Args:
            jobs: Also run the job worker, and the recovery before it.

        Yields:
            Control while the container serves.

        Raises:
            RuntimeError: The container is already running.
        """
        if not self._run.acquire(blocking=False):
            message = "this container is already running; run it once (or through its app)"
            raise RuntimeError(message)
        instance = ExitStack()
        try:
            # Held while it runs: a move to PostgreSQL refuses meanwhile (#698).
            instance.enter_context(using_instance(self.engine))
            _log_outbound(self.settings)
            await migrate(self.engine)
            await warn_unless_session(self.engine)  # a transaction-mode pooler (#279)
            if self.search_choice is not None:
                await self.search_choice.choose(create=True)
            await self.index_backends.open()  # one that does not answer stops the start
            await warm_ai(self.retrieval, self.local, self.local_roles)
            index = await self.retrieval.get_search_index_state()
            if index.needs_rebuild:
                stored = (
                    "has no recorded format"
                    if index.stored_format is None
                    else f"is in format {index.stored_format}"
                )
                logger.warning(
                    "The search index %s; this version writes format %s. It keeps answering as "
                    "it was built; `exactdocs reindex` rebuilds it while serving.",
                    stored,
                    index.current_format,
                )
            with held(self.work_owner) if self.work_owner else nullcontext():
                # The usage counts served while it runs are written in the background, and
                # once more at the end, before the engine is disposed.
                async with flushing(self.usage.flush_usage, every=USAGE_FLUSH_SECONDS):
                    if jobs:
                        # Fetch folders a crash left behind: on SQLite this process is the data
                        # dir's one job runner; on PostgreSQL only those of processes now gone.
                        sweep = sweep_abandoned_work if self.work_owner else sweep_stale_fetches
                        await asyncio.to_thread(sweep, self.settings.data_dir / WORK_DIR)
                        async with (
                            self.job_worker.running(),
                            self._embedding_queued(),
                            revalidating(
                                self.identity.revalidate_external_accounts,
                                every=self.settings.auth.revalidate_poll_seconds,
                            ),
                            self._drift_watched(),
                            checking(self.release_check),
                        ):
                            yield
                    else:
                        yield
        finally:
            try:
                self.local.close()  # queued local model calls are dropped, not waited for
                if self.sign_in_client is not None:
                    await self.sign_in_client.aclose()
                await self.index_backends.close()
                await self.engine.dispose()
            finally:
                instance.close()
                self._run.release()
